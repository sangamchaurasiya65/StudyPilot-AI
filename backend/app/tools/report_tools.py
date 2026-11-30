from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.tools.registry import ToolRegistry, ToolSpec


def generate_research_report(
    title: str,
    paper_ids: List[str],
    content_markdown: str,
    citations: List[Dict[str, Any]],
    run_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Persist a synthesized Markdown research report grounded in library papers."""
    if not paper_ids:
        return {"ok": False, "error": "At least one paper_id is required."}
    if not citations:
        return {"ok": False, "error": "At least one source citation is required."}

    client = get_supabase_client()
    pq = client.table("papers").select("id, title").in_("id", paper_ids)
    if user_id:
        pq = pq.eq("user_id", user_id)
    found = (pq.execute()).data or []
    found_ids = {row["id"] for row in found}
    missing = [pid for pid in paper_ids if pid not in found_ids]
    if missing:
        return {"ok": False, "error": f"Unknown paper_ids in report: {missing}"}

    row = {
        "run_id": run_id,
        "user_id": user_id,
        "title": title.strip(),
        "paper_ids": paper_ids,
        "content_markdown": content_markdown.strip(),
        "citations": citations,
        "verified": False,
        "verification_details": {},
    }
    resp = client.table("research_reports").insert(row).execute()
    report = resp.data[0] if resp.data else row
    return {"ok": True, "report": report}


def register_report_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="generate_research_report",
            description=(
                "Save a final synthesized Markdown research report referencing verified paper_ids and citations."
            ),
            permission_tier=PermissionTier.MUTATION,
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "paper_ids": {"type": "array", "items": {"type": "string"}},
                    "content_markdown": {"type": "string"},
                    "citations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "paper_id": {"type": "string"},
                                "page_number": {"type": "integer"},
                                "note": {"type": "string"},
                            },
                            "required": ["paper_id", "page_number"],
                        },
                    },
                },
                "required": ["title", "paper_ids", "content_markdown", "citations"],
            },
            handler=generate_research_report,
        )
    )

