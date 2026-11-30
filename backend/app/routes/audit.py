from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.agent.orchestrator import orchestrator
from app.auth.dependencies import get_current_user
from app.models.agent import KillSwitchRequest
from app.models.auth import AuthenticatedUser
from app.safety.audit_logger import audit_logger
from app.safety.kill_switch import kill_switch

router = APIRouter(prefix="/api", tags=["Safety & Audit"])


@router.get("/agent/kill-switch")
async def get_kill_switch_status() -> dict:
    return kill_switch.get_state(refresh=True)


@router.post("/agent/kill-switch")
async def toggle_kill_switch(
    payload: KillSwitchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    state = kill_switch.set_state(active=payload.active, reason=payload.reason)
    if payload.active:
        orchestrator.cancel_active_tasks()
    audit_logger.log_event(
        user_id=current_user.id,
        event_type="kill_switch_toggled",
        status="activated" if payload.active else "reset",
        input_summary={"active": payload.active, "reason": payload.reason},
        output_summary=state,
    )
    return state


@router.get("/audit-logs")
async def list_audit_logs(
    run_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    logs = audit_logger.list_logs(run_id=run_id, user_id=current_user.id, limit=limit)
    return {"logs": logs, "count": len(logs)}
