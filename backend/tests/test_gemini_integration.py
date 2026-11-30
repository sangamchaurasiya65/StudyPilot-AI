from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
from typing import Any, Dict, List

import httpx
import pytest

from app.agent.orchestrator import AgentOrchestrator
from app.config import Settings
from app.models.agent import AgentRunRequest, PermissionTier
from app.safety.audit_logger import audit_logger
from app.safety.kill_switch import kill_switch
from app.services.llm_client import (
    GeminiAuthError,
    GeminiModelError,
    GeminiQuotaError,
    GeminiResponseValidationError,
    LLMClient,
    LLMNotConfiguredError,
    LLMProviderError,
)
from app.tools import build_default_registry
from app.tools.note_tools import analyze_paper_pdf, save_grounded_notes
from app.tools.registry import ToolContext, ToolRegistry, ToolSpec
from app.tools.verify_tools import verify_operation


def _gemini_settings(api_key: str = "AIzaTestDummyKeyNotReal123456") -> Settings:
    return Settings(
        llm_provider="gemini",
        llm_api_key=api_key,
        llm_model="gemini-3.1-flash-lite",
        llm_retry_delay_seconds=0.0,
        supabase_url="",
        supabase_service_role_key="",
        max_tool_calls_per_run=4,
    )


class _MockAsyncClient:
    """Drop-in replacement for httpx.AsyncClient that inspects requests and replays responses."""

    def __init__(self, handler) -> None:
        self._handler = handler

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def post(self, url: str, headers: dict, json: dict):
        return self._handler(url, headers, json)


# ---------- 1. Successful Gemini API Calls ----------


def test_gemini_tool_calling_success_and_thought_signature_preserved(monkeypatch):
    captured_requests: List[dict] = []

    def handler(url, headers, body):
        captured_requests.append({"url": url, "headers": headers, "body": body})
        if len(captured_requests) == 1:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "role": "model",
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "read_paper_chunks",
                                            "args": {"paper_id": "p-123", "page_start": 1},
                                        },
                                        "thoughtSignature": "sig-abc-999",
                                    }
                                ],
                            },
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 18, "totalTokenCount": 68},
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "role": "model",
                            "parts": [{"text": "Verified summary from page 1."}],
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda **_kw: _MockAsyncClient(handler))
    client = LLMClient(_gemini_settings())
    registry = build_default_registry()

    async def scenario():
        messages: List[Dict[str, Any]] = [{"role": "user", "content": "Read paper p-123"}]
        r1 = await client.chat_with_tools(
            system_prompt="Be grounded.",
            messages=messages,
            tools_openai=[],
            tools_gemini=registry.to_gemini_declarations(),
        )
        assert len(r1.tool_calls) == 1
        assert r1.tool_calls[0].name == "read_paper_chunks"
        assert r1.usage["totalTokenCount"] == 68

        messages.append({"role": "assistant", "content": r1.text, **r1.raw_assistant_message})
        messages.append(
            {
                "role": "tool",
                "tool_call_id": r1.tool_calls[0].id,
                "name": "read_paper_chunks",
                "content": {"ok": True, "chunks": [{"page_number": 1, "content": "Hello world"}]},
            }
        )
        r2 = await client.chat_with_tools(
            system_prompt="Be grounded.",
            messages=messages,
            tools_openai=[],
            tools_gemini=registry.to_gemini_declarations(),
        )
        assert r2.text == "Verified summary from page 1."
        assert r2.tool_calls == []

    asyncio.run(scenario())

    # Key passed securely in header (not URL query string), and thoughtSignature preserved on turn 2
    assert "x-goog-api-key" in captured_requests[0]["headers"]
    assert "key=" not in captured_requests[0]["url"]
    turn2_contents = captured_requests[1]["body"]["contents"]
    assert turn2_contents[1]["parts"][0]["thoughtSignature"] == "sig-abc-999"


def test_gemini_structured_plan_success(monkeypatch):
    plan_payload = {
        "objective": "Analyze paper and save verified notes",
        "requires_pdf_ingestion": False,
        "steps": [
            {"step_number": 1, "action": "Read extracted chunks", "tool_hint": "read_paper_chunks", "rationale": "Need source text"},
            {"step_number": 2, "action": "Save grounded notes", "tool_hint": "save_grounded_notes", "rationale": "Persist citations"},
            {"step_number": 3, "action": "Verify database records", "tool_hint": "verify_operation", "rationale": "Confirm integrity"},
        ],
        "expected_outputs": ["study_notes", "verification"],
    }

    def handler(_url, _headers, body):
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"role": "model", "parts": [{"text": json.dumps(plan_payload)}]},
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda **_kw: _MockAsyncClient(handler))
    client = LLMClient(_gemini_settings())
    plan = asyncio.run(
        client.generate_structured_plan(
            goal="Analyze paper and save grounded notes",
            paper_ids=["p-1"],
            available_tools=["read_paper_chunks", "save_grounded_notes", "verify_operation"],
        )
    )
    assert len(plan.steps) == 3
    assert plan.steps[0].tool_hint == "read_paper_chunks"


def test_gemini_pdf_analysis_and_grounded_notes(monkeypatch):
    analysis_json = {
        "summary": "The paper introduces a deterministic verification layer for research notes.",
        "methodology": "Extracts page-anchored chunks with PyMuPDF and validates quotes.",
        "limitations": "Scanned image PDFs require OCR.",
        "key_findings": [
            {
                "claim": "Deterministic verification prevents ungrounded claims",
                "page_number": 1,
                "evidence_quote": "deterministic verification prevents ungrounded claims in study notes",
            }
        ],
    }

    def handler(_url, _headers, _body):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"role": "model", "parts": [{"text": json.dumps(analysis_json)}]},
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda **_kw: _MockAsyncClient(handler))

    @dataclass
    class _Resp:
        data: List[dict]

    class _FakeTable:
        def __init__(self, rows: List[dict]) -> None:
            self._rows = rows
            self._op = "select"
            self._payload = None
            self._filters: List[tuple[str, Any]] = []

        def select(self, *_a):
            self._op = "select"
            return self

        def insert(self, row):
            self._op = "insert"
            item = dict(row)
            item.setdefault("id", f"row-{len(self._rows) + 1}")
            self._payload = [item]
            return self

        def update(self, values):
            self._op = "update"
            self._payload = values
            return self

        def eq(self, col, val):
            self._filters.append((col, val))
            return self

        def order(self, *_a, **_kw):
            return self

        def limit(self, *_a):
            return self

        def execute(self):
            if self._op == "insert":
                self._rows.extend(self._payload)
                return _Resp(list(self._payload))
            matched = [r for r in self._rows if all(r.get(c) == v for c, v in self._filters)]
            if self._op == "update":
                for r in matched:
                    r.update(self._payload)
                return _Resp(matched)
            return _Resp(matched)

    class _FakeDB:
        def __init__(self) -> None:
            self.tables = {
                "papers": [{"id": "paper-1", "title": "StudyPilot Verification", "page_count": 1, "status": "ingested"}],
                "paper_chunks": [
                    {
                        "paper_id": "paper-1",
                        "page_number": 1,
                        "chunk_index": 0,
                        "content": "We show that deterministic verification prevents ungrounded claims in study notes.",
                    }
                ],
                "study_notes": [],
            }

        def table(self, name: str):
            return _FakeTable(self.tables[name])

    fake_db = _FakeDB()
    monkeypatch.setattr("app.tools.note_tools.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.tools.verify_tools.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.tools.note_tools.LLMClient", lambda: LLMClient(_gemini_settings()))

    analysis_res = asyncio.run(analyze_paper_pdf(paper_id="paper-1"))
    assert analysis_res["ok"] is True

    saved = save_grounded_notes(
        paper_id="paper-1",
        summary=analysis_res["analysis"]["summary"],
        key_findings=analysis_res["analysis"]["key_findings"],
        methodology=analysis_res["analysis"]["methodology"],
        limitations=analysis_res["analysis"]["limitations"],
    )
    assert saved["ok"] is True

    verified = verify_operation(paper_id="paper-1")
    assert verified["verified"] is True
    assert fake_db.tables["study_notes"][0]["verified"] is True


# ---------- 2. Failed Gemini API Calls & Validation ----------


def test_gemini_missing_api_key_raises():
    client = LLMClient(_gemini_settings(api_key=""))
    with pytest.raises(LLMNotConfiguredError):
        asyncio.run(
            client.chat_with_tools(
                system_prompt="test",
                messages=[{"role": "user", "content": "hi"}],
                tools_openai=[],
                tools_gemini=[],
            )
        )


def test_gemini_http_auth_and_rate_limit_errors(monkeypatch):
    secret_key = "AIzaSecretValueShouldNotLeak999"
    client = LLMClient(_gemini_settings(api_key=secret_key))

    cases = [
        (
            400,
            {"error": {"code": 400, "message": "API key not valid.", "details": [{"reason": "API_KEY_INVALID"}]}},
            GeminiAuthError,
        ),
        (401, {"error": {"code": 401, "message": "Unauthorized"}}, GeminiAuthError),
        (429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}, GeminiQuotaError),
        (404, {"error": {"code": 404, "status": "NOT_FOUND", "message": "Model not found"}}, GeminiModelError),
        (503, {"error": {"code": 503, "message": "Model overloaded"}}, GeminiModelError),
        (500, "upstream error", LLMProviderError),
    ]

    for status_code, body, expected_exc in cases:
        def handler(_url, _headers, _body, code=status_code, payload=body):
            if isinstance(payload, dict):
                return httpx.Response(code, json=payload)
            return httpx.Response(code, text=payload)

        monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda h=handler, **_kw: _MockAsyncClient(h))
        with pytest.raises(expected_exc) as exc_info:
            asyncio.run(
                client.chat_with_tools(
                    system_prompt="test",
                    messages=[{"role": "user", "content": "hi"}],
                    tools_openai=[],
                    tools_gemini=[],
                )
            )
        assert secret_key not in str(exc_info.value)


def test_gemini_timeout_handled_cleanly(monkeypatch):
    class _TimeoutClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        async def post(self, *_a, **_kw):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda **_kw: _TimeoutClient())
    client = LLMClient(_gemini_settings())
    with pytest.raises(LLMProviderError, match="timed out"):
        asyncio.run(
            client.chat_with_tools(
                system_prompt="test",
                messages=[{"role": "user", "content": "hi"}],
                tools_openai=[],
                tools_gemini=[],
            )
        )


def test_gemini_response_validation_blocks_safety_and_malformed_calls(monkeypatch):
    client = LLMClient(_gemini_settings())

    # Safety finishReason blocked
    monkeypatch.setattr(
        "app.services.llm_client.httpx.AsyncClient",
        lambda **_kw: _MockAsyncClient(
            lambda *_a: httpx.Response(200, json={"candidates": [{"finishReason": "SAFETY", "content": {"parts": []}}]})
        ),
    )
    with pytest.raises(GeminiResponseValidationError, match="SAFETY"):
        asyncio.run(
            client.chat_with_tools(
                system_prompt="test",
                messages=[{"role": "user", "content": "hi"}],
                tools_openai=[],
                tools_gemini=[],
            )
        )

    # Malformed functionCall args (list instead of object)
    monkeypatch.setattr(
        "app.services.llm_client.httpx.AsyncClient",
        lambda **_kw: _MockAsyncClient(
            lambda *_a: httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [{"functionCall": {"name": "read_paper_chunks", "args": ["bad"]}}]
                            },
                        }
                    ]
                },
            )
        ),
    )
    with pytest.raises(GeminiResponseValidationError, match="must be a JSON object"):
        asyncio.run(
            client.chat_with_tools(
                system_prompt="test",
                messages=[{"role": "user", "content": "hi"}],
                tools_openai=[],
                tools_gemini=[],
            )
        )

    # Invalid JSON in structured plan
    monkeypatch.setattr(
        "app.services.llm_client.httpx.AsyncClient",
        lambda **_kw: _MockAsyncClient(
            lambda *_a: httpx.Response(
                200,
                json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "{not-json"}]}}]},
            )
        ),
    )
    with pytest.raises(GeminiResponseValidationError, match="schema validation"):
        asyncio.run(
            client.generate_structured_plan(
                goal="Plan a study workflow",
                paper_ids=[],
                available_tools=["search_library"],
            )
        )


def test_tool_registry_rejects_missing_or_unexpected_args(monkeypatch):
    monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
    kill_switch._active = False
    registry = build_default_registry()
    ctx = ToolContext(run_id="run-val", require_approval_for_mutations=False)

    res = asyncio.run(
        registry.execute(
            tool_name="read_paper_chunks",
            arguments={"unexpected_field": 1},
            ctx=ctx,
            tool_call_id="tc-bad",
        )
    )
    assert res["ok"] is False
    assert "Invalid arguments" in res["error"]


def test_orchestrator_enforces_max_tool_calls_limit(monkeypatch):
    @dataclass
    class _Resp:
        data: List[dict]

    class _FakeTable:
        def __init__(self, rows: List[dict]) -> None:
            self._rows = rows
            self._op = "select"
            self._payload = None
            self._filters = []

        def insert(self, row):
            self._op = "insert"
            self._payload = [dict(row)]
            return self

        def update(self, values):
            self._op = "update"
            self._payload = values
            return self

        def select(self, *_a):
            self._op = "select"
            return self

        def eq(self, col, val):
            self._filters.append((col, val))
            return self

        def limit(self, *_a):
            return self

        def execute(self):
            if self._op == "insert":
                self._rows.extend(self._payload)
                return _Resp(list(self._payload))
            matched = [r for r in self._rows if all(r.get(c) == v for c, v in self._filters)]
            if self._op == "update":
                for r in matched:
                    r.update(self._payload)
            return _Resp(matched)

    class _FakeDB:
        def __init__(self) -> None:
            self.tables = {"agent_runs": []}

        def table(self, name: str):
            return _FakeTable(self.tables.setdefault(name, []))

    fake_db = _FakeDB()
    monkeypatch.setattr("app.agent.orchestrator.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr("app.agent.orchestrator.get_settings", lambda: _gemini_settings())
    monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
    kill_switch._active = False

    # Return 5 tool calls in a single turn when max_tool_calls_per_run=4
    def handler(_url, _headers, body):
        if body.get("generationConfig", {}).get("responseMimeType") == "application/json":
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "objective": "Loop test",
                                                "requires_pdf_ingestion": False,
                                                "steps": [{"step_number": 1, "action": "Ping tool"}],
                                            }
                                        )
                                    }
                                ]
                            },
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"functionCall": {"name": "ping", "args": {}}}
                                for _ in range(5)
                            ]
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.llm_client.httpx.AsyncClient", lambda **_kw: _MockAsyncClient(handler))

    reg = ToolRegistry()
    reg.register(
        ToolSpec(
            name="ping",
            description="Ping",
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={"type": "object", "properties": {}},
            handler=lambda: {"ok": True},
        )
    )
    orch = AgentOrchestrator(registry=reg, llm_client=LLMClient(_gemini_settings()))

    async def scenario():
        run = await orch.start_run(AgentRunRequest(goal="Trigger tool limit safely"))
        for _ in range(40):
            cur = orch.get_run(run["id"])
            if cur["status"] in {"failed", "completed"}:
                break
            await asyncio.sleep(0.02)
        final = orch.get_run(run["id"])
        assert final["status"] == "failed"
        assert "max_tool_calls_per_run=4" in final["error_message"]

    asyncio.run(scenario())
    logs = audit_logger.list_logs(limit=20)
    assert any(l.get("event_type") == "plan_generated" for l in logs)

