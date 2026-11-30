from __future__ import annotations

from typing import Optional

from fastapi import Header, HTTPException, status
import httpx

from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError
from app.models.auth import AuthenticatedUser


def _auth_headers(service_key: str, bearer: Optional[str] = None) -> dict:
    headers = {"apikey": service_key, "Content-Type": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    return headers


async def fetch_supabase_user(access_token: str) -> AuthenticatedUser:
    """Validate a Supabase Auth JWT via GoTrue /auth/v1/user without mutating DB clients."""
    settings = get_settings()
    if not settings.supabase_configured:
        raise DatabaseNotConfiguredError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                url,
                headers=_auth_headers(settings.supabase_service_role_key, bearer=access_token),
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Unable to reach Supabase Auth service: {type(exc).__name__}",
        ) from exc

    if resp.status_code in {401, 403}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session.",
        )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not verify authentication token.",
        )

    data = resp.json()
    meta = data.get("user_metadata") or {}
    return AuthenticatedUser(
        id=str(data["id"]),
        email=str(data.get("email") or ""),
        full_name=str(meta.get("full_name") or ""),
    )


async def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    """FastAPI dependency enforcing Bearer token authentication on protected routes."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide Authorization: Bearer <token>.",
        )
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token.",
        )
    return await fetch_supabase_user(token)
