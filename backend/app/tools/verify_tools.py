from __future__ import annotations

from typing import List, Optional

from app.database.supabase_client import get_supabase_client
from app.models.agent import PermissionTier
from app.tools.note_tools import validate_findings_against_chunks
from app.tools.registry import ToolRegistry, ToolSpec


def verify_operation(
    paper_id: Optional[str] = None,
    note_id: Optional[str] = None,
    report_id: Optional[str] = None,
    run_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict:
    """Deterministically verify persisted papers, grounded notes, tasks, and reports in Supabase."""
    client = get_supabase_client()
    checks_passed: List[str] = []
    failures: List[str] = []

    if paper_id:
        pq = client.table("papers").select("id, title, page_count").eq("id", paper_id)
        if user_id:
            pq = pq.eq("user_id", user_id)
        p_resp = pq.limit(1).execute()
        c_resp = client.table("paper_chunks").select("page_number, content").eq("paper_id", paper_id).execute()
        chunks = c_resp.data or []
        if not p_resp.data or not chunks:
            failures.append(f"Paper {paper_id} missing or has 0 extracted chunks.")
        else:
            checks_passed.append(f"Paper '{p_resp.data[0]['title']}' verified with {len(chunks)} chunks.")

        notes_q = client.table("study_notes").select("*").eq("paper_id", paper_id)
        if user_id:
            notes_q = notes_q.eq("user_id", user_id)
        if note_id:
            notes_q = notes_q.eq("id", note_id)
        notes = (notes_q.execute()).data or []
        if not notes:
            failures.append(f"No study notes found for paper {paper_id}.")
        else:
            for note in notes:
                ok, errs = validate_findings_against_chunks(note.get("key_findings") or [], chunks)
                client.table("study_notes").update(
                    {
                        "verified": ok,
                        "verification_details": {"verified": ok, "errors": errs},
                    }
                ).eq("id", note["id"]).execute()
                if ok:
                    checks_passed.append(f"Study note {note['id']} verified against extracted page quotes.")
                else:
                    failures.extend(errs)

    if run_id:
        tq = client.table("study_tasks").select("*").eq("run_id", run_id)
        if user_id:
            tq = tq.eq("user_id", user_id)
        tasks = (tq.execute()).data or []
        if tasks:
            for t in tasks:
                has_due = bool(t.get("due_at"))
                client.table("study_tasks").update({"verified": has_due}).eq("id", t["id"]).execute()
                if has_due:
                    checks_passed.append(f"Task '{t['title']}' verified with deadline {t['due_at']}.")
                else:
                    failures.append(f"Task '{t['title']}' is missing a deadline.")

    if report_id:
        rq = client.table("research_reports").select("*").eq("id", report_id)
        if user_id:
            rq = rq.eq("user_id", user_id)
        rep_resp = rq.limit(1).execute()
        if not rep_resp.data:
            failures.append(f"Report {report_id} does not exist.")
        else:
            report = rep_resp.data[0]
            has_body = len((report.get("content_markdown") or "").strip()) >= 50
            has_citations = len(report.get("citations") or []) >= 1
            rep_ok = has_body and has_citations
            client.table("research_reports").update(
                {
                    "verified": rep_ok,
                    "verification_details": {
                        "has_body": has_body,
                        "citation_count": len(report.get("citations") or []),
                    },
                }
            ).eq("id", report_id).execute()
            if rep_ok:
                checks_passed.append(f"Report '{report['title']}' verified with {len(report['citations'])} citations.")
            else:
                failures.append("Report failed verification (requires >=50 chars body and >=1 citation).")

    if not any([paper_id, note_id, report_id, run_id]):
        failures.append("verify_operation requires at least one target ID (paper_id, note_id, report_id, or run_id).")

    verified = len(failures) == 0 and len(checks_passed) > 0
    return {
        "ok": verified,
        "verified": verified,
        "checks_passed": checks_passed,
        "failures": failures,
    }


def register_verify_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="verify_operation",
            description=(
                "Verify that papers, source-grounded notes, tasks, and reports actually exist in Supabase "
                "and pass grounding/deadline/citation integrity checks. Must be called before finishing."
            ),
            permission_tier=PermissionTier.READ_ONLY,
            parameters_schema={
                "type": "object",
                "properties": {
                    "paper_id": {"type": "string"},
                    "note_id": {"type": "string"},
                    "report_id": {"type": "string"},
                },
            },
            handler=verify_operation,
        )
    )

