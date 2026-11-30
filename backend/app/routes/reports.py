from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.database.supabase_client import get_supabase_client
from app.models.auth import AuthenticatedUser

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("")
async def list_reports(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    resp = (
        client.table("research_reports")
        .select("*")
        .eq("user_id", current_user.id)
        .order("created_at", desc=True)
        .execute()
    )
    return {"reports": resp.data or []}


@router.get("/{report_id}")
async def get_report(
    report_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    resp = (
        client.table("research_reports")
        .select("*")
        .eq("id", str(report_id))
        .eq("user_id", current_user.id)
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Report not found")
    return {"report": resp.data[0]}
