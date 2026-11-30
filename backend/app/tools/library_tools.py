from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.tools.registry import ToolRegistry, ToolSpec


def search_library(
    collection: Optional[str] = None,
    status: Optional[str] = None,
    query: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """List or search papers stored in the Supabase library."""
    client = get_supabase_client()
    q = (
        client.table("papers")
        .select("id, title, authors, page_count, collection, topic_tags, status, source_url, created_at")
        .order("created_at", desc=True)
    )
    if user_id:
        q = q.eq("user_id", user_id)
    if collection:
        q = q.eq("collection", collection)
    if status:
        q = q.eq("status", status)
    papers = (q.execute()).data or []

    if query:
        needle = query.strip().lower()
        papers = [
            p
            for p in papers
            if needle in (p.get("title") or "").lower()
            or needle in (p.get("collection") or "").lower()
            or any(needle in t.lower() for t in (p.get("topic_tags") or []))
        ]

    return {"ok": True, "count": len(papers), "papers": papers}


def organize_library(
    paper_id: str,
    collection: str,
    topic_tags: List[str],
    status: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Assign a paper to a collection, update topic tags, and optionally update status."""
    client = get_supabase_client()
    updates: dict = {
        "collection": collection.strip() or "Uncategorized",
        "topic_tags": [t.strip() for t in topic_tags if t.strip()],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if status in {"ingested", "analyzed", "archived"}:
        updates["status"] = status

    q = client.table("papers").update(updates).eq("id", paper_id)
    if user_id:
        q = q.eq("user_id", user_id)
    resp = q.execute()
    if not resp.data:
        return {"ok": False, "error": f"Paper {paper_id} not found."}
    return {"ok": True, "paper": resp.data[0]}


def register_library_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="search_library",
            description="Search or list research papers currently stored in the StudyPilot library.",
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string"},
                    "status": {"type": "string", "enum": ["ingested", "analyzed", "archived"]},
                    "query": {"type": "string"},
                },
            },
            handler=search_library,
        )
    )

    registry.register(
        ToolSpec(
            name="organize_library",
            description="Organize a research paper into a collection with topic tags and status.",
            permission_tier=PermissionTier.MUTATION,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string"},
                    "collection": {"type": "string"},
                    "topic_tags": {"type": "array", "items": {"type": "string"}},
                    "status": {"type": "string", "enum": ["ingested", "analyzed", "archived"]},
                },
                "required": ["paper_id", "collection", "topic_tags"],
            },
            handler=organize_library,
        )
    )

