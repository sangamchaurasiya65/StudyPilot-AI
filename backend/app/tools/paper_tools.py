from __future__ import annotations

from typing import List, Optional

from app.config import get_settings
from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.safety.url_guard import UnsafeUrlError
from app.services.pdf_service import (
    PdfIngestionError,
    download_url_content,
    extract_html_from_bytes,
    extract_pdf_from_bytes,
    persist_ingested_extracted,
)
from app.tools.registry import ToolRegistry, ToolSpec


async def fetch_and_ingest_paper_url(
    url: str,
    collection: str = "Uncategorized",
    topic_tags: Optional[List[str]] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Download a remote PDF or HTML article (with SSRF protection), extract chunks, and store in Supabase."""
    settings = get_settings()
    try:
        final_url, raw_bytes, kind = await download_url_content(url, settings=settings)
        fallback = final_url.rstrip("/").rsplit("/", 1)[-1] or "Remote Source"
        if kind == "pdf":
            extracted = extract_pdf_from_bytes(raw_bytes, fallback_title=fallback)
            ext = "pdf"
        else:
            extracted = extract_html_from_bytes(raw_bytes, fallback_title=fallback)
            ext = "html"

        res = persist_ingested_extracted(
            raw_bytes=raw_bytes,
            extracted=extracted,
            file_ext=ext,
            source_type="url",
            source_url=final_url,
            collection=collection,
            topic_tags=topic_tags or [],
            user_id=user_id,
            settings=settings,
        )
        return {
            "ok": True,
            "content_kind": kind,
            "paper_id": res["paper"]["id"],
            "title": res["paper"]["title"],
            "page_count": res["paper"]["page_count"],
            "chunks_inserted": res["chunks_inserted"],
            "deduplicated": res["deduplicated"],
            "final_url": final_url,
        }
    except (UnsafeUrlError, PdfIngestionError) as exc:
        return {"ok": False, "error": str(exc)}


def read_paper_chunks(
    paper_id: str,
    page_start: int = 1,
    page_end: Optional[int] = None,
    query: Optional[str] = None,
    limit: int = 12,
    user_id: Optional[str] = None,
) -> dict:
    """Read extracted page-anchored chunks of a paper from Supabase."""
    client = get_supabase_client()
    pq = (
        client.table("papers")
        .select("id, title, authors, page_count, collection, status")
        .eq("id", paper_id)
    )
    if user_id:
        pq = pq.eq("user_id", user_id)
    paper_resp = pq.limit(1).execute()
    if not paper_resp.data:
        return {"ok": False, "error": f"Paper {paper_id} not found."}

    q = (
        client.table("paper_chunks")
        .select("page_number, chunk_index, section_title, content")
        .eq("paper_id", paper_id)
        .gte("page_number", max(1, page_start))
        .order("page_number")
        .order("chunk_index")
    )
    if page_end is not None:
        q = q.lte("page_number", page_end)

    chunks = (q.execute()).data or []
    if query:
        needle = query.strip().lower()
        chunks = [c for c in chunks if needle in (c.get("content") or "").lower()]

    sliced = chunks[: max(1, min(limit, 30))]
    return {
        "ok": True,
        "paper": paper_resp.data[0],
        "total_matching_chunks": len(chunks),
        "chunks": sliced,
    }


def register_paper_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="fetch_and_ingest_paper_url",
            description=(
                "Fetch a research paper PDF or HTML web article from an external HTTP/HTTPS URL "
                "(including arXiv /abs/ links), extract text chunks, and store it in the Supabase library."
            ),
            permission_tier=PermissionTier.NETWORK_FETCH,
            parameters_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "HTTP/HTTPS PDF or arXiv paper URL"},
                    "collection": {"type": "string", "description": "Library collection name"},
                    "topic_tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Topic tags for categorization",
                    },
                },
                "required": ["url"],
            },
            handler=fetch_and_ingest_paper_url,
        )
    )

    registry.register(
        ToolSpec(
            name="read_paper_chunks",
            description=(
                "Read extracted text chunks with exact page numbers for a paper in the library. "
                "Always read chunks before generating source-grounded notes."
            ),
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string", "description": "UUID of the paper"},
                    "page_start": {"type": "integer", "description": "Starting 1-based page number"},
                    "page_end": {"type": "integer", "description": "Optional ending 1-based page number"},
                    "query": {"type": "string", "description": "Optional keyword filter"},
                    "limit": {"type": "integer", "description": "Max chunks to return (default 12)"},
                },
                "required": ["paper_id"],
            },
            handler=read_paper_chunks,
        )
    )

