from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth.dependencies import get_current_user
from app.database.supabase_client import get_supabase_client
from app.models.auth import AuthenticatedUser
from app.models.domain import StudyTaskCreate, StudyTaskUpdate
from app.models.research import TaskListResponse, TaskSingleResponse

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.get(
    "",
    response_model=TaskListResponse,
    summary="List reading tasks and deadlines",
)
async def list_tasks(
    task_status: Optional[str] = Query(default=None, alias="status"),
    paper_id: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskListResponse:
    """Fetch reading tasks from Supabase for the authenticated user."""
    client = get_supabase_client()
    q = (
        client.table("study_tasks")
        .select("*")
        .eq("user_id", current_user.id)
        .order("due_at", desc=False)
    )
    if task_status:
        q = q.eq("status", task_status)
    if paper_id:
        q = q.eq("paper_id", paper_id)
    resp = q.execute()
    rows = resp.data or []
    return TaskListResponse(tasks=rows, count=len(rows))


@router.post(
    "",
    response_model=TaskSingleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a reading task with optional deadline",
)
async def create_task(
    payload: StudyTaskCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskSingleResponse:
    """Insert a reading task into Supabase scoped to the authenticated user."""
    client = get_supabase_client()
    if payload.paper_id:
        paper_check = (
            client.table("papers")
            .select("id")
            .eq("id", str(payload.paper_id))
            .eq("user_id", current_user.id)
            .limit(1)
            .execute()
        )
        if not paper_check.data:
            raise HTTPException(
                status_code=404,
                detail=f"Referenced paper '{payload.paper_id}' was not found.",
            )

    row = {
        "user_id": current_user.id,
        "paper_id": str(payload.paper_id) if payload.paper_id else None,
        "title": payload.title.strip(),
        "description": payload.description.strip(),
        "priority": payload.priority,
        "due_at": payload.due_at.isoformat() if payload.due_at else None,
        "status": "todo",
        "verified": bool(payload.due_at),
    }
    resp = client.table("study_tasks").insert(row).execute()
    if not resp.data:
        raise HTTPException(
            status_code=502,
            detail="Supabase did not return the created task record.",
        )
    return TaskSingleResponse(task=resp.data[0])


@router.patch(
    "/{task_id}",
    response_model=TaskSingleResponse,
    summary="Update task status, priority, or deadline",
)
async def update_task(
    task_id: UUID,
    payload: StudyTaskUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> TaskSingleResponse:
    """Update an existing reading task owned by the authenticated user."""
    client = get_supabase_client()
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update.")
    if "due_at" in updates and updates["due_at"] is not None:
        updates["due_at"] = updates["due_at"].isoformat()
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    resp = (
        client.table("study_tasks")
        .update(updates)
        .eq("id", str(task_id))
        .eq("user_id", current_user.id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskSingleResponse(task=resp.data[0])


@router.delete(
    "/{task_id}",
    summary="Delete a study task",
)
async def delete_task(
    task_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    resp = (
        client.table("study_tasks")
        .delete()
        .eq("id", str(task_id))
        .eq("user_id", current_user.id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"ok": True, "deleted_id": str(task_id)}
