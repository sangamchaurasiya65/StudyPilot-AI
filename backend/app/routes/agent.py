from __future__ import annotations

import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.agent.orchestrator import orchestrator
from app.auth.dependencies import get_current_user
from app.models.agent import AgentRunRequest, ApprovalDecisionRequest
from app.models.auth import AuthenticatedUser
from app.safety.audit_logger import audit_logger
from app.safety.kill_switch import KillSwitchActiveError
from app.services.llm_client import LLMNotConfiguredError

router = APIRouter(prefix="/api/agent", tags=["Agent"])


@router.get("/runs")
async def list_agent_runs(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    return {"runs": orchestrator.list_runs(user_id=current_user.id)}


@router.post("/runs")
async def start_agent_run(
    payload: AgentRunRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    try:
        run = await orchestrator.start_run(payload, user_id=current_user.id)
        return {"run": run}
    except KillSwitchActiveError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except LLMNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/runs/{run_id}")
async def get_agent_run(
    run_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    try:
        return {"run": orchestrator.get_run(str(run_id), user_id=current_user.id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/runs/{run_id}/approve")
async def approve_pending_tool(
    run_id: UUID,
    payload: ApprovalDecisionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    try:
        run = await orchestrator.handle_approval(str(run_id), payload, user_id=current_user.id)
        return {"run": run}
    except KillSwitchActiveError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    """Authenticated Server-Sent Events stream for a user's run."""
    run_id_str = str(run_id)
    try:
        current_run = orchestrator.get_run(run_id_str, user_id=current_user.id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    queue = audit_logger.subscribe(run_id_str)

    async def event_generator():
        try:
            existing = list(
                reversed(
                    audit_logger.list_logs(
                        run_id=run_id_str, user_id=current_user.id, limit=50
                    )
                )
            )
            terminal_seen = False
            for item in existing:
                yield f"data: {json.dumps(item)}\n\n"
                if item.get("event_type") in {"run_completed", "run_failed", "run_aborted"}:
                    terminal_seen = True

            if terminal_seen or current_run.get("status") in {
                "completed",
                "failed",
                "aborted_kill_switch",
            }:
                return

            while True:
                try:
                    entry = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(entry)}\n\n"
                    if entry.get("event_type") in {"run_completed", "run_failed", "run_aborted"}:
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            audit_logger.unsubscribe(run_id_str, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
