from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agent.prompts import build_agent_system_prompt
from app.config import Settings, get_settings
from app.database.supabase_client import get_supabase_client
from app.models.agent import AgentRunRequest, ApprovalDecisionRequest
from app.safety.audit_logger import audit_logger
from app.safety.kill_switch import KillSwitchActiveError, kill_switch
from app.services.llm_client import LLMClient, LLMNotConfiguredError, ToolCall
from app.tools import build_default_registry
from app.tools.registry import ApprovalRequiredError, ToolContext, ToolRegistry


@dataclass
class RunSessionState:
    run_id: str
    goal: str
    paper_ids: List[str]
    max_steps: int
    require_approval_for_mutations: bool
    user_id: Optional[str] = None
    messages: List[Dict[str, Any]] = field(default_factory=list)
    step_count: int = 0
    tool_call_count: int = 0
    executed_tools: List[str] = field(default_factory=list)
    plan_generated: bool = False
    verification_reminded: bool = False
    pending_tool_calls: List[ToolCall] = field(default_factory=list)
    pending_index: int = 0
    task: Optional[asyncio.Task] = None


class AgentOrchestrator:
    """Autonomous Plan -> Act -> Observe -> Verify execution engine."""

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        self.registry = registry or build_default_registry()
        self.llm_client = llm_client
        self._sessions: Dict[str, RunSessionState] = {}

    def _get_llm(self, settings: Settings) -> LLMClient:
        return self.llm_client or LLMClient(settings)

    def _update_run_row(self, run_id: str, values: Dict[str, Any]) -> dict:
        client = get_supabase_client()
        resp = client.table("agent_runs").update(values).eq("id", run_id).execute()
        return resp.data[0] if resp.data else {"id": run_id, **values}

    async def start_run(
        self,
        request: AgentRunRequest,
        user_id: Optional[str] = None,
    ) -> dict:
        kill_switch.assert_allowed("starting new agent run")
        settings = get_settings()
        if not settings.llm_configured:
            raise LLMNotConfiguredError(
                "LLM_API_KEY is not configured. Set LLM_API_KEY in backend/.env."
            )
        client = get_supabase_client(settings)

        run_id = str(uuid4())
        max_steps = request.max_steps or settings.max_agent_steps
        require_approval = (
            request.require_approval_for_mutations
            if request.require_approval_for_mutations is not None
            else settings.require_approval_for_mutations
        )
        paper_id_strs = [str(pid) for pid in request.paper_ids]

        row = {
            "id": run_id,
            "user_id": user_id,
            "goal": request.goal.strip(),
            "status": "running",
            "step_count": 0,
            "max_steps": max_steps,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        inserted = client.table("agent_runs").insert(row).execute()
        run_record = inserted.data[0] if inserted.data else row

        session = RunSessionState(
            run_id=run_id,
            goal=request.goal.strip(),
            paper_ids=paper_id_strs,
            max_steps=max_steps,
            require_approval_for_mutations=require_approval,
            user_id=user_id,
            messages=[{"role": "user", "content": request.goal.strip()}],
        )
        self._sessions[run_id] = session

        audit_logger.log_event(
            run_id=run_id,
            user_id=user_id,
            event_type="run_started",
            status="running",
            input_summary={
                "goal": session.goal,
                "paper_ids": paper_id_strs,
                "max_steps": max_steps,
                "max_tool_calls": settings.max_tool_calls_per_run,
                "require_approval_for_mutations": require_approval,
            },
        )

        session.task = asyncio.create_task(self._execute_loop(session))
        return run_record

    async def handle_approval(
        self,
        run_id: str,
        decision: ApprovalDecisionRequest,
        user_id: Optional[str] = None,
    ) -> dict:
        session = self._sessions.get(run_id)
        if not session or (user_id is not None and session.user_id != user_id):
            raise KeyError(f"Run {run_id} not found")
        if not session.pending_tool_calls:
            raise ValueError("No pending approval found for this run.")

        kill_switch.assert_allowed("resuming agent run")

        pending_tc = session.pending_tool_calls[session.pending_index]
        audit_logger.log_event(
            run_id=run_id,
            user_id=session.user_id,
            event_type="approval_decision",
            tool_name=pending_tc.name,
            status="approved" if decision.approved else "rejected",
            input_summary={"tool_call_id": pending_tc.id, "reason": decision.reason},
        )

        self._update_run_row(
            run_id,
            {"status": "running", "pending_approval": None},
        )

        if decision.approved:
            session.task = asyncio.create_task(
                self._execute_loop(session, approved_tool_call_id=pending_tc.id)
            )
        else:
            session.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": pending_tc.id,
                    "name": pending_tc.name,
                    "content": {
                        "ok": False,
                        "error": f"User rejected tool execution: {decision.reason or 'Denied by operator.'}",
                    },
                }
            )
            session.pending_index += 1
            if session.pending_index >= len(session.pending_tool_calls):
                session.pending_tool_calls = []
                session.pending_index = 0
            session.task = asyncio.create_task(self._execute_loop(session))

        return self.get_run(run_id, user_id=user_id)

    def get_run(self, run_id: str, user_id: Optional[str] = None) -> dict:
        client = get_supabase_client()
        q = client.table("agent_runs").select("*").eq("id", run_id)
        if user_id:
            q = q.eq("user_id", user_id)
        resp = q.limit(1).execute()
        if not resp.data:
            raise KeyError(f"Run {run_id} not found")
        return resp.data[0]

    def list_runs(self, limit: int = 25, user_id: Optional[str] = None) -> List[dict]:
        client = get_supabase_client()
        q = (
            client.table("agent_runs")
            .select("*")
            .order("started_at", desc=True)
            .limit(limit)
        )
        if user_id:
            q = q.eq("user_id", user_id)
        resp = q.execute()
        return resp.data or []

    def cancel_active_tasks(self) -> int:
        """Cancel any active background asyncio tasks (e.g. kill switch or shutdown)."""
        cancelled = 0
        for session in self._sessions.values():
            if session.task and not session.task.done():
                session.task.cancel()
                cancelled += 1
        return cancelled

    def cleanup_orphaned_runs(self) -> None:
        """Mark leftover 'running' runs from prior crashed/restarted processes as failed."""
        settings = get_settings()
        if not settings.supabase_configured:
            return
        try:
            client = get_supabase_client(settings)
            now = datetime.now(timezone.utc).isoformat()
            client.table("agent_runs").update(
                {
                    "status": "failed",
                    "error_message": "Server restarted before background run completed.",
                    "ended_at": now,
                }
            ).eq("status", "running").execute()
        except Exception:
            return

    async def _maybe_generate_plan(
        self,
        session: RunSessionState,
        llm: LLMClient,
    ) -> None:
        if session.plan_generated or not hasattr(llm, "generate_structured_plan"):
            session.plan_generated = True
            return

        available_tools = [spec.name for spec in self.registry.list_specs()]
        started = time.perf_counter()
        plan = await llm.generate_structured_plan(
            goal=session.goal,
            paper_ids=session.paper_ids,
            available_tools=available_tools,
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        session.plan_generated = True

        plan_dict = plan.model_dump()
        audit_logger.log_event(
            run_id=session.run_id,
            user_id=session.user_id,
            event_type="plan_generated",
            status="success",
            input_summary={"goal": session.goal},
            output_summary=plan_dict,
            duration_ms=duration_ms,
        )

        steps_text = "\n".join(
            f"{s.step_number}. {s.action}" + (f" [tool: {s.tool_hint}]" if s.tool_hint else "")
            for s in plan.steps
        )
        session.messages.append(
            {
                "role": "user",
                "content": (
                    "Structured execution plan generated for your task:\n"
                    f"Objective: {plan.objective}\n"
                    f"{steps_text}\n\n"
                    "Execute this plan step by step using the registered backend tools."
                ),
            }
        )

    async def _execute_loop(
        self,
        session: RunSessionState,
        approved_tool_call_id: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        llm = self._get_llm(settings)
        system_prompt = build_agent_system_prompt(session.paper_ids)
        tools_oai = self.registry.to_openai_tools()
        tools_gem = self.registry.to_gemini_declarations()

        try:
            kill_switch.assert_allowed(f"agent_run:{session.run_id}:plan")
            await self._maybe_generate_plan(session, llm)

            while session.step_count < session.max_steps:
                kill_switch.assert_allowed(f"agent_run:{session.run_id}:step")

                # Drain any pending tool calls first (e.g., resuming after approval)
                if session.pending_tool_calls:
                    while session.pending_index < len(session.pending_tool_calls):
                        if session.tool_call_count >= settings.max_tool_calls_per_run:
                            raise RuntimeError(
                                f"Execution halted after reaching max_tool_calls_per_run={settings.max_tool_calls_per_run}."
                            )

                        tc = session.pending_tool_calls[session.pending_index]
                        ctx = ToolContext(
                            run_id=session.run_id,
                            require_approval_for_mutations=session.require_approval_for_mutations,
                            user_id=session.user_id,
                            approved_tool_call_id=approved_tool_call_id,
                        )
                        try:
                            result = await self.registry.execute(
                                tool_name=tc.name,
                                arguments=tc.arguments,
                                ctx=ctx,
                                tool_call_id=tc.id,
                            )
                        except ApprovalRequiredError as ap_err:
                            self._update_run_row(
                                session.run_id,
                                {
                                    "status": "awaiting_approval",
                                    "pending_approval": {
                                        "tool_call_id": tc.id,
                                        "tool_name": ap_err.tool_name,
                                        "permission_tier": ap_err.tier.value,
                                        "arguments": ap_err.arguments,
                                        "requested_at": datetime.now(timezone.utc).isoformat(),
                                    },
                                },
                            )
                            return

                        approved_tool_call_id = None
                        session.tool_call_count += 1
                        if result.get("ok", True):
                            session.executed_tools.append(tc.name)

                        session.messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "name": tc.name,
                                "content": result,
                            }
                        )
                        session.pending_index += 1

                    session.pending_tool_calls = []
                    session.pending_index = 0

                # Next reasoning / planning step
                session.step_count += 1
                self._update_run_row(session.run_id, {"step_count": session.step_count})
                kill_switch.assert_allowed(f"agent_run:{session.run_id}:llm")

                audit_logger.log_event(
                    run_id=session.run_id,
                    user_id=session.user_id,
                    event_type="agent_step",
                    status="running",
                    input_summary={"step": session.step_count, "max_steps": session.max_steps},
                )

                llm_started = time.perf_counter()
                response = await llm.chat_with_tools(
                    system_prompt=system_prompt,
                    messages=session.messages,
                    tools_openai=tools_oai,
                    tools_gemini=tools_gem,
                )
                llm_duration_ms = int((time.perf_counter() - llm_started) * 1000)

                audit_logger.log_event(
                    run_id=session.run_id,
                    user_id=session.user_id,
                    event_type="llm_call",
                    status="success",
                    input_summary={
                        "provider": settings.llm_provider,
                        "model": settings.llm_model,
                        "step": session.step_count,
                    },
                    output_summary={
                        "finish_reason": getattr(response, "finish_reason", "STOP"),
                        "tool_calls_count": len(response.tool_calls),
                        "tool_names": [tc.name for tc in response.tool_calls],
                        "usage": getattr(response, "usage", {}),
                    },
                    duration_ms=llm_duration_ms,
                )

                assistant_entry: Dict[str, Any] = {
                    "role": "assistant",
                    "content": response.text,
                    **response.raw_assistant_message,
                }
                session.messages.append(assistant_entry)

                if response.tool_calls:
                    session.pending_tool_calls = response.tool_calls
                    session.pending_index = 0
                    continue

                # Enforce real verification before concluding if mutating tools ran
                mutated_study_data = any(
                    t in {"save_grounded_notes", "create_study_task", "generate_research_report"}
                    for t in session.executed_tools
                )
                if (
                    mutated_study_data
                    and "verify_operation" not in session.executed_tools
                    and not session.verification_reminded
                    and self.registry.get("verify_operation") is not None
                    and session.step_count < session.max_steps
                ):
                    session.verification_reminded = True
                    session.messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Before concluding, you MUST call `verify_operation` on the affected "
                                "paper_id and/or report_id to verify persisted records in Supabase."
                            ),
                        }
                    )
                    continue

                self._update_run_row(
                    session.run_id,
                    {
                        "status": "completed",
                        "final_summary": response.text or "Completed.",
                        "ended_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                audit_logger.log_event(
                    run_id=session.run_id,
                    user_id=session.user_id,
                    event_type="run_completed",
                    status="completed",
                    output_summary={
                        "steps_used": session.step_count,
                        "tool_calls_executed": session.tool_call_count,
                        "executed_tools": session.executed_tools,
                        "summary": response.text[:400],
                    },
                )
                return

            # Exceeded step budget
            msg = f"Agent stopped after reaching max_steps={session.max_steps}."
            self._update_run_row(
                session.run_id,
                {
                    "status": "failed",
                    "error_message": msg,
                    "ended_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            audit_logger.log_event(
                run_id=session.run_id,
                event_type="run_failed",
                status="failed",
                output_summary={"error": msg, "executed_tools": session.executed_tools},
            )

        except asyncio.CancelledError:
            self._update_run_row(
                session.run_id,
                {
                    "status": "aborted_kill_switch",
                    "error_message": "Background task cancelled by kill switch or shutdown.",
                    "ended_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            audit_logger.log_event(
                run_id=session.run_id,
                event_type="run_aborted",
                status="aborted_kill_switch",
                output_summary={"error": "Task cancelled", "executed_tools": session.executed_tools},
            )
        except KillSwitchActiveError as ks_err:
            self._update_run_row(
                session.run_id,
                {
                    "status": "aborted_kill_switch",
                    "error_message": str(ks_err),
                    "ended_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            audit_logger.log_event(
                run_id=session.run_id,
                event_type="run_aborted",
                status="aborted_kill_switch",
                output_summary={"error": str(ks_err), "executed_tools": session.executed_tools},
            )
        except Exception as exc:
            self._update_run_row(
                session.run_id,
                {
                    "status": "failed",
                    "error_message": str(exc),
                    "ended_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            audit_logger.log_event(
                run_id=session.run_id,
                event_type="run_failed",
                status="failed",
                output_summary={"error": str(exc), "executed_tools": session.executed_tools},
            )


orchestrator = AgentOrchestrator()
