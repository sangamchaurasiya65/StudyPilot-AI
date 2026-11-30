from __future__ import annotations

import asyncio
from dataclasses import dataclass
import inspect
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.config import get_settings
from app.models.agent import PermissionTier
from app.safety.audit_logger import audit_logger
from app.safety.kill_switch import KillSwitchActiveError, kill_switch
from app.safety.permissions import evaluate_tool_permission


class ApprovalRequiredError(RuntimeError):
    """Raised when a tool call requires explicit user approval before running."""

    def __init__(self, tool_name: str, tier: PermissionTier, arguments: Dict[str, Any]) -> None:
        super().__init__(f"Approval required for tool '{tool_name}'")
        self.tool_name = tool_name
        self.tier = tier
        self.arguments = arguments


@dataclass
class ToolContext:
    run_id: str
    require_approval_for_mutations: bool
    user_id: Optional[str] = None
    approved_tool_call_id: Optional[str] = None


@dataclass
class ToolSpec:
    name: str
    description: str
    permission_tier: PermissionTier
    parameters_schema: Dict[str, Any]
    handler: Callable[..., Any | Awaitable[Any]]


class ToolRegistry:
    """Central registry of real backend tools with safety enforcement and auditing."""

    def __init__(self) -> None:
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def list_specs(self) -> List[ToolSpec]:
        return list(self._tools.values())

    def to_openai_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters_schema,
                },
            }
            for spec in self._tools.values()
        ]

    def to_gemini_declarations(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters_schema,
            }
            for spec in self._tools.values()
        ]

    async def execute(
        self,
        *,
        tool_name: str,
        arguments: Dict[str, Any],
        ctx: ToolContext,
        tool_call_id: str,
    ) -> Dict[str, Any]:
        kill_switch.assert_allowed(f"tool:{tool_name}")

        spec = self._tools.get(tool_name)
        if not spec:
            err = {"ok": False, "error": f"Unknown tool '{tool_name}'"}
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="tool_call",
                tool_name=tool_name,
                status="failed",
                input_summary=arguments,
                output_summary=err,
            )
            return err

        if not isinstance(arguments, dict):
            err = {"ok": False, "error": f"Tool '{tool_name}' arguments must be a JSON object."}
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="tool_call",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status="failed",
                input_summary={"raw_type": type(arguments).__name__},
                output_summary=err,
            )
            return err

        schema_props = spec.parameters_schema.get("properties") or {}
        required_keys = spec.parameters_schema.get("required") or []
        missing_keys = [k for k in required_keys if k not in arguments or arguments[k] is None]
        unknown_keys = [k for k in arguments if schema_props and k not in schema_props]
        if missing_keys or unknown_keys:
            err = {
                "ok": False,
                "error": (
                    f"Invalid arguments for '{tool_name}': "
                    f"missing={missing_keys}, unexpected={unknown_keys}"
                ),
            }
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="tool_call",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status="failed",
                input_summary=arguments,
                output_summary=err,
            )
            return err

        decision = evaluate_tool_permission(
            tool_name=tool_name,
            tier=spec.permission_tier,
            require_approval_for_mutations=ctx.require_approval_for_mutations,
        )
        if decision.outcome == "deny":
            err = {"ok": False, "error": decision.reason}
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="permission_denied",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status="denied",
                input_summary=arguments,
                output_summary=err,
            )
            return err

        if decision.outcome == "require_approval" and ctx.approved_tool_call_id != tool_call_id:
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="approval_requested",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status="awaiting_approval",
                input_summary=arguments,
                output_summary={"reason": decision.reason},
            )
            raise ApprovalRequiredError(tool_name, spec.permission_tier, arguments)

        settings = get_settings()
        started = time.perf_counter()
        try:
            call_kwargs = dict(arguments)
            sig = inspect.signature(spec.handler)
            if "run_id" in sig.parameters:
                call_kwargs["run_id"] = ctx.run_id
            if "user_id" in sig.parameters and ctx.user_id is not None:
                call_kwargs["user_id"] = ctx.user_id

            if inspect.iscoroutinefunction(spec.handler):
                result = await asyncio.wait_for(
                    spec.handler(**call_kwargs),
                    timeout=settings.tool_timeout_seconds,
                )
            else:
                result = await asyncio.wait_for(
                    asyncio.to_thread(spec.handler, **call_kwargs),
                    timeout=settings.tool_timeout_seconds,
                )

            duration_ms = int((time.perf_counter() - started) * 1000)
            payload = result if isinstance(result, dict) else {"result": result}
            status = "success" if payload.get("ok", True) else "failed"
            audit_logger.log_event(
                run_id=ctx.run_id,
                user_id=ctx.user_id,
                event_type="tool_call",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status=status,
                input_summary=arguments,
                output_summary=payload,
                duration_ms=duration_ms,
            )
            return payload

        except KillSwitchActiveError:
            raise
        except Exception as exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            err = {"ok": False, "error": str(exc)}
            audit_logger.log_event(
                run_id=ctx.run_id,
                event_type="tool_call",
                tool_name=tool_name,
                permission_tier=spec.permission_tier.value,
                status="failed",
                input_summary=arguments,
                output_summary=err,
                duration_ms=duration_ms,
            )
            return err

