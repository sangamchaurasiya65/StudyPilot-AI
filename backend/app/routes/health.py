from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.database.supabase_client import check_database_health
from app.models.research import HealthResponse

router = APIRouter(prefix="/api", tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API, database, and LLM readiness",
)
async def health_check() -> HealthResponse:
    """Report real runtime readiness across backend, Supabase database, and LLM config."""
    settings = get_settings()
    db_status = check_database_health(settings)
    overall_ok = db_status.get("status") == "connected" and settings.llm_configured
    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        environment=settings.app_env,
        database=db_status,
        llm={
            "configured": settings.llm_configured,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
        },
        safety={
            "max_agent_steps": settings.max_agent_steps,
            "require_approval_for_mutations": settings.require_approval_for_mutations,
        },
    )

