from __future__ import annotations

from typing import Optional

from app.agent.orchestrator import orchestrator
from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError
from app.models.agent import AgentRunRequest
from app.models.research import ResearchRequest
from app.safety.kill_switch import kill_switch
from app.safety.url_guard import validate_external_url
from app.services.llm_client import LLMNotConfiguredError


async def submit_research_request(
    payload: ResearchRequest,
    user_id: Optional[str] = None,
) -> dict:
    """Validate safety controls, external prerequisites, and launch a real research run."""
    kill_switch.assert_allowed("submitting research request")

    if payload.source_url:
        validate_external_url(payload.source_url, resolve_dns=False)

    settings = get_settings()
    if not settings.supabase_configured:
        raise DatabaseNotConfiguredError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )
    if not settings.llm_configured:
        raise LLMNotConfiguredError(
            "LLM_API_KEY is not configured. Set LLM_API_KEY in backend/.env before starting autonomous research."
        )

    goal_text = payload.goal.strip()
    if payload.source_url:
        goal_text = f"{goal_text}\n\nTarget paper URL: {payload.source_url.strip()}"

    run = await orchestrator.start_run(
        AgentRunRequest(
            goal=goal_text,
            paper_ids=payload.paper_ids,
            max_steps=payload.max_steps,
            require_approval_for_mutations=payload.require_approval_for_mutations,
        ),
        user_id=user_id,
    )
    return {"status": "accepted", "run": run}

