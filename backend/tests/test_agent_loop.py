from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List

import pytest

from app.agent.orchestrator import AgentOrchestrator
from app.models.agent import AgentRunRequest, ApprovalDecisionRequest, PermissionTier
from app.safety.kill_switch import kill_switch
from app.services.llm_client import LLMResponse, ToolCall
from app.tools.registry import ToolRegistry, ToolSpec


@dataclass
class _FakeResp:
    data: List[dict]


class _FakeTable:
    def __init__(self, rows: List[dict]) -> None:
        self._rows = rows
        self._op = "select"
        self._payload = None
        self._filters: List[tuple[str, Any]] = []

    def select(self, *_args):
        self._op = "select"
        return self

    def insert(self, row):
        self._op = "insert"
        self._payload = row if isinstance(row, list) else [row]
        return self

    def update(self, values):
        self._op = "update"
        self._payload = values
        return self

    def eq(self, col, val):
        self._filters.append((col, val))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        if self._op == "insert":
            self._rows.extend(self._payload)
            return _FakeResp(list(self._payload))
        matched = [
            r for r in self._rows if all(r.get(c) == v for c, v in self._filters)
        ]
        if self._op == "update":
            for r in matched:
                r.update(self._payload)
            return _FakeResp(matched)
        return _FakeResp(matched)


class _FakeSupabase:
    def __init__(self) -> None:
        self.tables: Dict[str, List[dict]] = {"agent_runs": []}

    def table(self, name: str) -> _FakeTable:
        self.tables.setdefault(name, [])
        return _FakeTable(self.tables[name])


class _FakeLLM:
    def __init__(self, responses: List[LLMResponse]) -> None:
        self._responses = list(responses)

    async def chat_with_tools(self, **_kwargs) -> LLMResponse:
        return self._responses.pop(0)


def test_agent_loop_with_approval_gate(monkeypatch):
    fake_db = _FakeSupabase()
    monkeypatch.setattr("app.agent.orchestrator.get_supabase_client", lambda *_a, **_kw: fake_db)
    monkeypatch.setattr(kill_switch, "sync_from_db", lambda: None)
    kill_switch._active = False

    executed: List[str] = []
    reg = ToolRegistry()
    reg.register(
        ToolSpec(
            name="read_step",
            description="Read step",
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={"type": "object", "properties": {}},
            handler=lambda: (executed.append("read_step") or {"ok": True}),
        )
    )
    reg.register(
        ToolSpec(
            name="mutate_step",
            description="Mutate step",
            permission_tier=PermissionTier.MUTATION,
            parameters_schema={"type": "object", "properties": {}},
            handler=lambda: (executed.append("mutate_step") or {"ok": True}),
        )
    )

    llm = _FakeLLM(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="tc1", name="read_step", arguments={})]),
            LLMResponse(text="", tool_calls=[ToolCall(id="tc2", name="mutate_step", arguments={})]),
            LLMResponse(text="All steps verified and done.", tool_calls=[]),
        ]
    )

    orch = AgentOrchestrator(registry=reg, llm_client=llm)

    async def scenario():
        run = await orch.start_run(
            AgentRunRequest(
                goal="Test autonomous loop with approval",
                require_approval_for_mutations=True,
            )
        )
        run_id = run["id"]
        # Wait briefly for loop to hit approval gate
        for _ in range(30):
            current = orch.get_run(run_id)
            if current["status"] == "awaiting_approval":
                break
            await asyncio.sleep(0.02)
        assert orch.get_run(run_id)["status"] == "awaiting_approval"
        assert executed == ["read_step"]

        await orch.handle_approval(run_id, ApprovalDecisionRequest(approved=True))
        for _ in range(30):
            current = orch.get_run(run_id)
            if current["status"] == "completed":
                break
            await asyncio.sleep(0.02)

        final = orch.get_run(run_id)
        assert final["status"] == "completed"
        assert executed == ["read_step", "mutate_step"]

    asyncio.run(scenario())

