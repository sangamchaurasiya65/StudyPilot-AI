from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.tools.registry import ToolRegistry, ToolSpec


def list_study_tasks(
    paper_id: Optional[str] = None,
    status: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Fetch reading tasks and deadlines from Supabase."""
    client = get_supabase_client()
    q = client.table("study_tasks").select("*").order("due_at", desc=False)
    if user_id:
        q = q.eq("user_id", user_id)
    if paper_id:
        q = q.eq("paper_id", paper_id)
    if status:
        q = q.eq("status", status)
    tasks = (q.execute()).data or []
    return {"ok": True, "count": len(tasks), "tasks": tasks}


def create_study_task(
    title: str,
    description: str = "",
    priority: str = "medium",
    due_at: Optional[str] = None,
    paper_id: Optional[str] = None,
    run_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Create a real reading task with deadline in Supabase."""
    if priority not in {"low", "medium", "high"}:
        return {"ok": False, "error": f"Invalid priority '{priority}'. Must be low, medium, or high."}

    parsed_due: Optional[str] = None
    if due_at:
        try:
            dt = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
            parsed_due = dt.isoformat()
        except ValueError as exc:
            return {"ok": False, "error": f"Invalid ISO-8601 due_at timestamp '{due_at}': {exc}"}

    client = get_supabase_client()
    if paper_id:
        pq = client.table("papers").select("id").eq("id", paper_id)
        if user_id:
            pq = pq.eq("user_id", user_id)
        p = pq.limit(1).execute()
        if not p.data:
            return {"ok": False, "error": f"Referenced paper_id '{paper_id}' does not exist."}

    row = {
        "paper_id": paper_id,
        "run_id": run_id,
        "user_id": user_id,
        "title": title.strip(),
        "description": description.strip(),
        "priority": priority,
        "due_at": parsed_due,
        "status": "todo",
        "verified": False,
    }
    resp = client.table("study_tasks").insert(row).execute()
    task = resp.data[0] if resp.data else row
    return {"ok": True, "task": task}


def register_task_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="list_study_tasks",
            description="List reading tasks and deadlines in the workspace.",
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string"},
                    "status": {"type": "string", "enum": ["todo", "in_progress", "completed"]},
                },
            },
            handler=list_study_tasks,
        )
    )

    registry.register(
        ToolSpec(
            name="create_study_task",
            description="Create a reading task with priority and ISO-8601 deadline linked to a paper.",
            permission_tier=PermissionTier.MUTATION,
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                    "due_at": {"type": "string", "description": "ISO-8601 deadline timestamp"},
                    "paper_id": {"type": "string"},
                },
                "required": ["title", "priority", "due_at"],
            },
            handler=create_study_task,
        )
    )

