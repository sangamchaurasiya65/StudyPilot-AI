from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.models.agent import GroundedAnalysisDraft, ResearchPlan


class LLMNotConfiguredError(RuntimeError):
    """Raised when LLM_API_KEY is missing."""


class LLMProviderError(RuntimeError):
    """Raised when the upstream LLM API fails."""


class GeminiAuthError(LLMProviderError):
    """Raised when the Gemini API key is rejected or unauthorized."""


class GeminiQuotaError(LLMProviderError):
    """Raised when the Gemini API quota or rate limit is exceeded."""


class GeminiModelError(LLMProviderError):
    """Raised when the configured Gemini model is unsupported, deprecated, or unavailable."""


class GeminiResponseValidationError(LLMProviderError):
    """Raised when a Gemini response fails structural, safety, or schema validation."""


_BLOCKED_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "MALFORMED_FUNCTION_CALL",
    "PROHIBITED_CONTENT",
    "BLOCKLIST",
    "SPII",
}


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    raw_assistant_message: Dict[str, Any] = field(default_factory=dict)
    finish_reason: str = "STOP"
    usage: Dict[str, Any] = field(default_factory=dict)


class LLMClient:
    """Unified tool-calling LLM client supporting Google Gemini and OpenAI-compatible APIs."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def _assert_configured(self) -> None:
        if not self.settings.llm_configured:
            raise LLMNotConfiguredError(
                "LLM_API_KEY is not configured. Set LLM_API_KEY in backend/.env."
            )

    def _gemini_url(self) -> str:
        base = (
            self.settings.llm_base_url.strip().rstrip("/")
            or "https://generativelanguage.googleapis.com/v1beta"
        )
        return f"{base}/models/{self.settings.llm_model}:generateContent"

    async def _post_gemini(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._assert_configured()
        url = self._gemini_url()
        timeout = float(self.settings.llm_timeout_seconds)
        max_attempts = max(1, 1 + int(getattr(self.settings, "llm_max_retries", 2)))
        base_delay = max(0.0, float(getattr(self.settings, "llm_retry_delay_seconds", 1.5)))

        resp: Optional[httpx.Response] = None
        for attempt in range(max_attempts):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(
                        url,
                        headers={"x-goog-api-key": self.settings.llm_api_key},
                        json=payload,
                    )
            except httpx.TimeoutException as exc:
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(base_delay * (attempt + 1))
                    continue
                raise LLMProviderError(
                    f"Gemini API request timed out after {timeout:.0f}s."
                ) from exc
            except httpx.RequestError as exc:
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(base_delay * (attempt + 1))
                    continue
                raise LLMProviderError(
                    f"Network error contacting Gemini API: {type(exc).__name__}"
                ) from exc

            if resp.status_code in {429, 503} and attempt + 1 < max_attempts:
                await asyncio.sleep(base_delay * (attempt + 1))
                continue
            break

        assert resp is not None

        if resp.status_code >= 400:
            err_msg = resp.text[:400]
            err_status = ""
            err_reason = ""
            try:
                err_body = resp.json().get("error") or {}
                if isinstance(err_body, dict):
                    err_msg = str(err_body.get("message") or err_msg)
                    err_status = str(err_body.get("status") or "").upper()
                    for detail in err_body.get("details") or []:
                        if isinstance(detail, dict) and detail.get("reason"):
                            err_reason = str(detail["reason"]).upper()
                            break
            except ValueError:
                pass

            if (
                resp.status_code in {401, 403}
                or err_reason == "API_KEY_INVALID"
                or "api key not valid" in err_msg.lower()
            ):
                raise GeminiAuthError(
                    f"Gemini API authentication failed (HTTP {resp.status_code}): {err_msg}"
                )
            if resp.status_code == 429 or err_status == "RESOURCE_EXHAUSTED":
                raise GeminiQuotaError(
                    f"Gemini API quota/rate limit exceeded (HTTP {resp.status_code}): {err_msg}"
                )
            if resp.status_code in {404, 503} or err_status == "NOT_FOUND":
                raise GeminiModelError(
                    f"Gemini model '{self.settings.llm_model}' error (HTTP {resp.status_code}): {err_msg}"
                )
            raise LLMProviderError(
                f"Gemini API error (HTTP {resp.status_code}): {err_msg}"
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise GeminiResponseValidationError("Gemini API returned invalid JSON.") from exc

        if not isinstance(data, dict):
            raise GeminiResponseValidationError("Gemini API response root must be a JSON object.")

        prompt_feedback = data.get("promptFeedback") or {}
        if prompt_feedback.get("blockReason"):
            raise GeminiResponseValidationError(
                f"Gemini blocked the prompt: {prompt_feedback['blockReason']}"
            )

        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise GeminiResponseValidationError(
                f"Gemini returned no candidates: {json.dumps(data)[:300]}"
            )

        finish_reason = str(candidates[0].get("finishReason") or "STOP").upper()
        if finish_reason in _BLOCKED_FINISH_REASONS:
            raise GeminiResponseValidationError(
                f"Gemini halted generation with finishReason={finish_reason}."
            )

        return data

    async def chat_with_tools(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools_openai: List[Dict[str, Any]],
        tools_gemini: List[Dict[str, Any]],
    ) -> LLMResponse:
        self._assert_configured()
        if self.settings.llm_provider == "gemini":
            return await self._call_gemini(system_prompt, messages, tools_gemini)
        return await self._call_openai(system_prompt, messages, tools_openai)

    async def _call_gemini(
        self,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        declarations: List[Dict[str, Any]],
    ) -> LLMResponse:
        contents: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg["role"]
            if role == "user":
                contents.append({"role": "user", "parts": [{"text": str(msg["content"])}]})
            elif role == "assistant":
                raw = msg.get("raw_gemini_content")
                if raw:
                    contents.append(raw)
                else:
                    contents.append({"role": "model", "parts": [{"text": str(msg.get("content", ""))}]})
            elif role == "tool":
                tool_result = msg["content"]
                response_obj = (
                    tool_result if isinstance(tool_result, dict) else {"result": tool_result}
                )
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": msg["name"],
                                    "response": response_obj,
                                }
                            }
                        ],
                    }
                )

        payload: Dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": self.settings.llm_temperature},
        }
        if declarations:
            payload["tools"] = [{"function_declarations": declarations}]

        data = await self._post_gemini(payload)
        candidate = data["candidates"][0]
        finish_reason = str(candidate.get("finishReason") or "STOP").upper()
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        if not isinstance(parts, list) or not parts:
            raise GeminiResponseValidationError("Gemini candidate contained no content parts.")

        texts: List[str] = []
        tool_calls: List[ToolCall] = []

        for part in parts:
            if not isinstance(part, dict):
                raise GeminiResponseValidationError("Malformed part entry in Gemini response.")
            if "text" in part and part["text"] is not None:
                texts.append(str(part["text"]))
            if "functionCall" in part:
                fc = part["functionCall"]
                if not isinstance(fc, dict) or not fc.get("name"):
                    raise GeminiResponseValidationError("Malformed functionCall in Gemini response.")
                args = fc.get("args", {})
                if args is None:
                    args = {}
                if not isinstance(args, dict):
                    raise GeminiResponseValidationError(
                        f"functionCall '{fc['name']}' args must be a JSON object."
                    )
                tool_calls.append(
                    ToolCall(
                        id=f"call_{uuid4().hex[:12]}",
                        name=str(fc["name"]),
                        arguments=args,
                    )
                )

        if not texts and not tool_calls:
            raise GeminiResponseValidationError(
                "Gemini response contained neither text nor valid function calls."
            )

        return LLMResponse(
            text="\n".join(texts).strip(),
            tool_calls=tool_calls,
            raw_assistant_message={"raw_gemini_content": content},
            finish_reason=finish_reason,
            usage=data.get("usageMetadata") or {},
        )

    async def generate_structured_plan(
        self,
        *,
        goal: str,
        paper_ids: List[str],
        available_tools: List[str],
    ) -> ResearchPlan:
        """Convert a natural-language research goal into a validated structured plan."""
        self._assert_configured()
        if self.settings.llm_provider != "gemini":
            return ResearchPlan(
                objective=goal.strip(),
                requires_pdf_ingestion=("http" in goal.lower()),
                steps=[
                    {"step_number": 1, "action": "Inspect or ingest target papers", "tool_hint": "search_library"},
                    {"step_number": 2, "action": "Read extracted chunks and save grounded notes", "tool_hint": "save_grounded_notes"},
                    {"step_number": 3, "action": "Verify persisted records", "tool_hint": "verify_operation"},
                ],
                expected_outputs=["study_notes", "study_tasks", "verification"],
            )

        plan_schema = {
            "type": "OBJECT",
            "properties": {
                "objective": {"type": "STRING"},
                "requires_pdf_ingestion": {"type": "BOOLEAN"},
                "steps": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "step_number": {"type": "INTEGER"},
                            "action": {"type": "STRING"},
                            "tool_hint": {"type": "STRING"},
                            "rationale": {"type": "STRING"},
                        },
                        "required": ["step_number", "action"],
                    },
                },
                "expected_outputs": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
            "required": ["objective", "requires_pdf_ingestion", "steps"],
        }

        payload = {
            "system_instruction": {
                "parts": [
                    {
                        "text": (
                            "Create a concise, concrete execution plan for StudyPilot AI using ONLY the "
                            f"available backend tools: {', '.join(available_tools)}."
                        )
                    }
                ]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"Research Goal: {goal.strip()}\n"
                                f"Pre-selected paper IDs: {', '.join(paper_ids) if paper_ids else 'None'}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": plan_schema,
            },
        }

        data = await self._post_gemini(payload)
        parts = (data["candidates"][0].get("content") or {}).get("parts") or []
        raw_json = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()
        if not raw_json:
            raise GeminiResponseValidationError("Gemini returned an empty structured plan.")

        try:
            return ResearchPlan.model_validate_json(raw_json)
        except ValidationError as exc:
            raise GeminiResponseValidationError(
                f"Gemini structured plan failed schema validation: {exc}"
            ) from exc

    async def analyze_paper_chunks(
        self,
        *,
        paper_title: str,
        chunks: List[Dict[str, Any]],
        focus_question: Optional[str] = None,
    ) -> GroundedAnalysisDraft:
        """Analyze extracted PDF chunks with Gemini and return validated page-grounded notes."""
        self._assert_configured()
        if not chunks:
            raise ValueError("Cannot analyze paper without extracted chunks.")

        excerpt_lines = [
            f"[Page {c['page_number']}] {c.get('content', '')[:1400]}"
            for c in chunks[:16]
        ]
        excerpts = "\n\n".join(excerpt_lines)

        analysis_schema = {
            "type": "OBJECT",
            "properties": {
                "summary": {"type": "STRING"},
                "methodology": {"type": "STRING"},
                "limitations": {"type": "STRING"},
                "key_findings": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "claim": {"type": "STRING"},
                            "page_number": {"type": "INTEGER"},
                            "evidence_quote": {"type": "STRING"},
                        },
                        "required": ["claim", "page_number", "evidence_quote"],
                    },
                },
            },
            "required": ["summary", "key_findings"],
        }

        payload = {
            "system_instruction": {
                "parts": [
                    {
                        "text": (
                            "Analyze the provided PDF excerpts strictly from the source text. "
                            "Every key finding MUST copy a verbatim evidence_quote (>= 12 chars) from "
                            "the exact [Page N] block where it appears."
                        )
                    }
                ]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"Paper Title: {paper_title}\n"
                                f"Focus: {focus_question or 'General research synthesis'}\n\n"
                                f"Extracted Pages:\n{excerpts}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": analysis_schema,
            },
        }

        data = await self._post_gemini(payload)
        parts = (data["candidates"][0].get("content") or {}).get("parts") or []
        raw_json = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()
        try:
            return GroundedAnalysisDraft.model_validate_json(raw_json)
        except ValidationError as exc:
            raise GeminiResponseValidationError(
                f"Gemini PDF analysis failed schema validation: {exc}"
            ) from exc

    async def _call_openai(
        self,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> LLMResponse:
        base = self.settings.llm_base_url.strip().rstrip("/") or "https://api.openai.com/v1"
        url = f"{base}/chat/completions"

        oai_messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            role = msg["role"]
            if role == "assistant" and msg.get("raw_openai_message"):
                oai_messages.append(msg["raw_openai_message"])
            elif role == "tool":
                oai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg["tool_call_id"],
                        "content": json.dumps(msg["content"]),
                    }
                )
            else:
                oai_messages.append({"role": role, "content": msg.get("content", "")})

        payload = {
            "model": self.settings.llm_model,
            "messages": oai_messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": self.settings.llm_temperature,
        }

        async with httpx.AsyncClient(timeout=float(self.settings.llm_timeout_seconds)) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self.settings.llm_api_key}"},
                json=payload,
            )

        if resp.status_code >= 400:
            raise LLMProviderError(f"OpenAI-compatible API error ({resp.status_code}): {resp.text[:500]}")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError(f"LLM returned no choices: {json.dumps(data)[:400]}")

        message = choices[0].get("message") or {}
        tool_calls: List[ToolCall] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                parsed_args = {}
            tool_calls.append(
                ToolCall(
                    id=tc.get("id") or f"call_{uuid4().hex[:12]}",
                    name=fn.get("name", ""),
                    arguments=parsed_args,
                )
            )

        return LLMResponse(
            text=(message.get("content") or "").strip(),
            tool_calls=tool_calls,
            raw_assistant_message={"raw_openai_message": message},
        )
