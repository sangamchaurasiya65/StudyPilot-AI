from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.services.llm_client import LLMClient, LLMNotConfiguredError, LLMProviderError
from app.tools.registry import ToolRegistry, ToolSpec

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")


def _normalize(text: str) -> str:
    return " ".join(_NON_ALNUM_RE.sub(" ", text.lower()).split())


def validate_findings_against_chunks(
    findings: List[Dict[str, Any]],
    chunks: List[Dict[str, Any]],
) -> tuple[bool, List[str]]:
    """Verify every finding cites an existing page and has a verifiable quote in extracted text."""
    if not findings:
        return False, ["At least one grounded key finding with page_number and evidence_quote is required."]

    page_texts: Dict[int, str] = {}
    for chunk in chunks:
        pnum = int(chunk["page_number"])
        page_texts[pnum] = f"{page_texts.get(pnum, '')} {_normalize(chunk.get('content', ''))}".strip()

    errors: List[str] = []
    for idx, item in enumerate(findings):
        page_num = item.get("page_number")
        quote = (item.get("evidence_quote") or "").strip()
        claim = (item.get("claim") or "").strip()
        if not claim:
            errors.append(f"Finding #{idx + 1} is missing 'claim'.")
            continue
        if not isinstance(page_num, int) or page_num not in page_texts:
            errors.append(f"Finding #{idx + 1} cites invalid page_number={page_num}.")
            continue
        norm_quote = _normalize(quote)
        if len(norm_quote) < 12:
            errors.append(f"Finding #{idx + 1} evidence_quote is too short to verify grounding.")
            continue

        target_text = page_texts[page_num]
        if norm_quote in target_text:
            continue

        # Allow high token-overlap check (e.g. minor line-wrap differences)
        quote_tokens = norm_quote.split()
        window_hits = sum(1 for tok in quote_tokens if tok in target_text)
        ratio = window_hits / max(len(quote_tokens), 1)
        if ratio < 0.85:
            errors.append(
                f"Finding #{idx + 1} quote not found on page {page_num} (match ratio {ratio:.2f})."
            )

    return len(errors) == 0, errors


def save_grounded_notes(
    paper_id: str,
    summary: str,
    key_findings: List[Dict[str, Any]],
    methodology: str = "",
    limitations: str = "",
    run_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Persist source-grounded study notes only if citations match extracted paper chunks."""
    client = get_supabase_client()
    pq = client.table("papers").select("id").eq("id", paper_id)
    if user_id:
        pq = pq.eq("user_id", user_id)
    if not pq.limit(1).execute().data:
        return {"ok": False, "error": f"Paper {paper_id} not found for current user."}

    cq = client.table("paper_chunks").select("page_number, content").eq("paper_id", paper_id)
    if user_id:
        cq = cq.eq("user_id", user_id)
    chunks = (cq.execute()).data or []
    if not chunks:
        return {"ok": False, "error": f"No extracted chunks found for paper {paper_id}."}

    valid, errors = validate_findings_against_chunks(key_findings, chunks)
    if not valid:
        return {
            "ok": False,
            "error": "Source-grounding check failed; notes were NOT saved.",
            "grounding_errors": errors,
        }

    row = {
        "paper_id": paper_id,
        "run_id": run_id,
        "user_id": user_id,
        "summary": summary.strip(),
        "key_findings": key_findings,
        "methodology": methodology.strip(),
        "limitations": limitations.strip(),
        "verified": False,
        "verification_details": {"precheck": "passed"},
    }
    resp = client.table("study_notes").insert(row).execute()
    uq = client.table("papers").update({"status": "analyzed"}).eq("id", paper_id)
    if user_id:
        uq = uq.eq("user_id", user_id)
    uq.execute()
    note = resp.data[0] if resp.data else row
    return {"ok": True, "note": note}


async def analyze_paper_pdf(
    paper_id: str,
    focus_question: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Analyze extracted PDF chunks via Gemini and verify quote grounding before returning."""
    client = get_supabase_client()
    pq = (
        client.table("papers")
        .select("id, title, page_count")
        .eq("id", paper_id)
    )
    if user_id:
        pq = pq.eq("user_id", user_id)
    paper_resp = pq.limit(1).execute()
    if not paper_resp.data:
        return {"ok": False, "error": f"Paper {paper_id} not found."}

    chunks_resp = (
        client.table("paper_chunks")
        .select("page_number, chunk_index, content")
        .eq("paper_id", paper_id)
        .order("page_number")
        .order("chunk_index")
        .execute()
    )
    chunks = chunks_resp.data or []
    if not chunks:
        return {"ok": False, "error": f"No extracted PDF chunks found for paper {paper_id}."}

    paper_title = paper_resp.data[0]["title"]
    try:
        draft = await LLMClient().analyze_paper_chunks(
            paper_title=paper_title,
            chunks=chunks,
            focus_question=focus_question,
        )
    except (LLMNotConfiguredError, LLMProviderError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}

    findings_dicts = [f.model_dump() for f in draft.key_findings]
    valid, errors = validate_findings_against_chunks(findings_dicts, chunks)
    if not valid:
        return {
            "ok": False,
            "error": "Gemini PDF analysis produced ungrounded quotes; rejected.",
            "grounding_errors": errors,
        }

    return {
        "ok": True,
        "paper_id": paper_id,
        "paper_title": paper_title,
        "analysis": {
            "summary": draft.summary,
            "methodology": draft.methodology,
            "limitations": draft.limitations,
            "key_findings": findings_dicts,
        },
    }


def register_note_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="analyze_paper_pdf",
            description=(
                "Run Gemini PDF content analysis on extracted chunks of a paper and verify that "
                "every returned finding cites an authentic page_number and verbatim evidence_quote."
            ),
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string", "description": "UUID of the paper to analyze"},
                    "focus_question": {
                        "type": "string",
                        "description": "Optional research question to focus the analysis",
                    },
                },
                "required": ["paper_id"],
            },
            handler=analyze_paper_pdf,
        )
    )

    registry.register(
        ToolSpec(
            name="save_grounded_notes",
            description=(
                "Save source-grounded study notes for a paper. Every key finding MUST include a "
                "real page_number and verbatim evidence_quote from read_paper_chunks, or it will be rejected."
            ),
            permission_tier=PermissionTier.MUTATION,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string"},
                    "summary": {"type": "string"},
                    "key_findings": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "claim": {"type": "string"},
                                "page_number": {"type": "integer"},
                                "evidence_quote": {"type": "string"},
                            },
                            "required": ["claim", "page_number", "evidence_quote"],
                        },
                    },
                    "methodology": {"type": "string"},
                    "limitations": {"type": "string"},
                },
                "required": ["paper_id", "summary", "key_findings"],
            },
            handler=save_grounded_notes,
        )
    )

