from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.models.auth import AuthenticatedUser
from app.models.research import ResearchRequest, ResearchResponse
from app.safety.url_guard import UnsafeUrlError
from app.services.llm_client import LLMNotConfiguredError
from app.services.research_service import submit_research_request

router = APIRouter(prefix="/api", tags=["Research"])


@router.post(
    "/research",
    response_model=ResearchResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit an autonomous research task",
)
async def start_research(
    payload: ResearchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchResponse:
    """Validate and dispatch a real user-scoped research run."""
    try:
        result = await submit_research_request(payload, user_id=current_user.id)
        return ResearchResponse(**result)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
