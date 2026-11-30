from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.auth.dependencies import get_current_user
from app.config import get_settings
from app.database.supabase_client import get_supabase_client
from app.models.auth import AuthenticatedUser
from app.models.domain import PaperUpdateRequest, PaperUrlRequest
from app.safety.audit_logger import audit_logger
from app.safety.url_guard import UnsafeUrlError
from app.services.pdf_service import (
    PdfIngestionError,
    download_url_content,
    extract_html_from_bytes,
    extract_pdf_from_bytes,
    persist_ingested_extracted,
    persist_ingested_pdf,
)

router = APIRouter(prefix="/api/papers", tags=["Papers"])


@router.get("")
async def list_papers(
    collection: Optional[str] = None,
    status: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    query = (
        client.table("papers")
        .select("*")
        .eq("user_id", current_user.id)
        .order("created_at", desc=True)
    )
    if collection:
        query = query.eq("collection", collection)
    if status:
        query = query.eq("status", status)
    resp = query.execute()
    return {"papers": resp.data or []}


@router.get("/{paper_id}")
async def get_paper_detail(
    paper_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    paper_id_str = str(paper_id)
    client = get_supabase_client()
    paper_resp = (
        client.table("papers")
        .select("*")
        .eq("id", paper_id_str)
        .eq("user_id", current_user.id)
        .limit(1)
        .execute()
    )
    if not paper_resp.data:
        raise HTTPException(status_code=404, detail="Paper not found")

    chunks_resp = (
        client.table("paper_chunks")
        .select("id, page_number, chunk_index, section_title, content")
        .eq("paper_id", paper_id_str)
        .eq("user_id", current_user.id)
        .order("page_number")
        .order("chunk_index")
        .execute()
    )
    notes_resp = (
        client.table("study_notes")
        .select("*")
        .eq("paper_id", paper_id_str)
        .eq("user_id", current_user.id)
        .order("created_at", desc=True)
        .execute()
    )
    return {
        "paper": paper_resp.data[0],
        "chunks": chunks_resp.data or [],
        "notes": notes_resp.data or [],
    }


@router.post("/upload")
async def upload_paper_pdf(
    file: UploadFile = File(...),
    collection: str = Form("Uncategorized"),
    topic_tags: str = Form(""),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    raw_bytes = await file.read()
    if len(raw_bytes) > settings.max_pdf_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_pdf_size_mb} MB limit.",
        )

    tags: List[str] = [t.strip() for t in topic_tags.split(",") if t.strip()]
    try:
        result = persist_ingested_pdf(
            pdf_bytes=raw_bytes,
            source_type="upload",
            fallback_title=file.filename or "Uploaded Paper",
            collection=collection,
            topic_tags=tags,
            user_id=current_user.id,
            settings=settings,
        )
    except PdfIngestionError as exc:
        audit_logger.log_event(
            user_id=current_user.id,
            event_type="paper_upload",
            status="failed",
            input_summary={"filename": file.filename, "collection": collection},
            output_summary={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    audit_logger.log_event(
        user_id=current_user.id,
        event_type="paper_upload",
        status="success",
        input_summary={"filename": file.filename, "collection": collection},
        output_summary={
            "paper_id": result["paper"]["id"],
            "chunks_inserted": result["chunks_inserted"],
            "deduplicated": result["deduplicated"],
        },
    )
    return result


@router.post("/from-url")
async def ingest_paper_url(
    payload: PaperUrlRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    try:
        final_url, raw_bytes, kind = await download_url_content(payload.url, settings=settings)
        fallback = final_url.rstrip("/").rsplit("/", 1)[-1] or "Remote Source"
        if kind == "pdf":
            extracted = extract_pdf_from_bytes(raw_bytes, fallback_title=fallback)
            ext = "pdf"
        else:
            extracted = extract_html_from_bytes(raw_bytes, fallback_title=fallback)
            ext = "html"

        result = persist_ingested_extracted(
            raw_bytes=raw_bytes,
            extracted=extracted,
            file_ext=ext,
            source_type="url",
            source_url=final_url,
            collection=payload.collection,
            topic_tags=payload.topic_tags,
            user_id=current_user.id,
            settings=settings,
        )
    except (UnsafeUrlError, PdfIngestionError) as exc:
        audit_logger.log_event(
            user_id=current_user.id,
            event_type="paper_url_ingest",
            status="failed",
            input_summary={"url": payload.url},
            output_summary={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    audit_logger.log_event(
        user_id=current_user.id,
        event_type="paper_url_ingest",
        status="success",
        input_summary={"url": payload.url},
        output_summary={
            "paper_id": result["paper"]["id"],
            "final_url": final_url,
            "chunks_inserted": result["chunks_inserted"],
        },
    )
    return result


@router.patch("/{paper_id}")
async def update_paper(
    paper_id: UUID,
    payload: PaperUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied to update.")
    resp = (
        client.table("papers")
        .update(updates)
        .eq("id", str(paper_id))
        .eq("user_id", current_user.id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Paper not found")
    return {"paper": resp.data[0]}


@router.delete("/{paper_id}")
async def delete_paper(
    paper_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    client = get_supabase_client()
    resp = (
        client.table("papers")
        .delete()
        .eq("id", str(paper_id))
        .eq("user_id", current_user.id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Paper not found")
    return {"ok": True, "deleted_id": str(paper_id)}
