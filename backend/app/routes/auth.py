from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
import httpx

from app.auth.dependencies import _auth_headers, get_current_user
from app.config import get_settings
from app.database.supabase_client import DatabaseNotConfiguredError, get_supabase_client
from app.models.auth import (
    AuthenticatedUser,
    AuthSessionResponse,
    LoginRequest,
    RefreshRequest,
    SignupRequest,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _ensure_profile_row(user: AuthenticatedUser) -> None:
    """Create default user_profiles row if it does not exist yet."""
    try:
        client = get_supabase_client()
        existing = (
            client.table("user_profiles")
            .select("id")
            .eq("id", user.id)
            .limit(1)
            .execute()
        )
        if not existing.data:
            client.table("user_profiles").insert(
                {
                    "id": user.id,
                    "email": user.email,
                    "full_name": user.full_name,
                }
            ).execute()
    except Exception:
        # Avoid blocking auth if migration 002 hasn't been run yet; /api/profile surfaces DB errors honestly.
        pass


def _extract_error_msg(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        return str(
            body.get("msg")
            or body.get("error_description")
            or body.get("message")
            or body.get("error")
            or f"Auth failed ({resp.status_code})"
        )
    except ValueError:
        return f"Auth failed ({resp.status_code})"


@router.post("/signup", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest) -> AuthSessionResponse:
    settings = get_settings()
    if not settings.supabase_configured:
        raise DatabaseNotConfiguredError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/signup"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            headers=_auth_headers(settings.supabase_service_role_key),
            json={
                "email": payload.email.strip().lower(),
                "password": payload.password,
                "data": {"full_name": payload.full_name.strip()},
            },
        )

    if resp.status_code >= 400:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_extract_error_msg(resp))

    data = resp.json()
    raw_user = data.get("user") or data
    user_id = raw_user.get("id")
    if not user_id:
        raise HTTPException(status_code=400, detail="Signup succeeded but user record was missing.")

    meta = raw_user.get("user_metadata") or {}
    user = AuthenticatedUser(
        id=str(user_id),
        email=str(raw_user.get("email") or payload.email.strip().lower()),
        full_name=str(meta.get("full_name") or payload.full_name.strip()),
    )
    _ensure_profile_row(user)

    access_token = data.get("access_token")
    requires_confirm = not bool(access_token)
    return AuthSessionResponse(
        user=user,
        access_token=access_token,
        refresh_token=data.get("refresh_token"),
        expires_in=data.get("expires_in"),
        requires_email_confirmation=requires_confirm,
        message=(
            "Account created. Please verify your email before logging in."
            if requires_confirm
            else "Account created and signed in."
        ),
    )


@router.post("/login", response_model=AuthSessionResponse)
async def login(payload: LoginRequest) -> AuthSessionResponse:
    settings = get_settings()
    if not settings.supabase_configured:
        raise DatabaseNotConfiguredError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            headers=_auth_headers(settings.supabase_service_role_key),
            json={
                "email": payload.email.strip().lower(),
                "password": payload.password,
            },
        )

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_extract_error_msg(resp),
        )

    data = resp.json()
    raw_user = data.get("user") or {}
    meta = raw_user.get("user_metadata") or {}
    user = AuthenticatedUser(
        id=str(raw_user["id"]),
        email=str(raw_user.get("email") or payload.email.strip().lower()),
        full_name=str(meta.get("full_name") or ""),
    )
    _ensure_profile_row(user)
    return AuthSessionResponse(
        user=user,
        access_token=data.get("access_token"),
        refresh_token=data.get("refresh_token"),
        expires_in=data.get("expires_in"),
        requires_email_confirmation=False,
        message="Signed in successfully.",
    )


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh_session(payload: RefreshRequest) -> AuthSessionResponse:
    settings = get_settings()
    if not settings.supabase_configured:
        raise DatabaseNotConfiguredError("Supabase is not configured.")

    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=refresh_token"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            headers=_auth_headers(settings.supabase_service_role_key),
            json={"refresh_token": payload.refresh_token},
        )

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token invalid or expired.",
        )

    data = resp.json()
    raw_user = data.get("user") or {}
    meta = raw_user.get("user_metadata") or {}
    user = AuthenticatedUser(
        id=str(raw_user["id"]),
        email=str(raw_user.get("email") or ""),
        full_name=str(meta.get("full_name") or ""),
    )
    return AuthSessionResponse(
        user=user,
        access_token=data.get("access_token"),
        refresh_token=data.get("refresh_token"),
        expires_in=data.get("expires_in"),
        message="Session refreshed.",
    )


@router.post("/logout")
async def logout(
    current_user: AuthenticatedUser = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict:
    settings = get_settings()
    token = (authorization or "")[7:].strip()
    if settings.supabase_configured and token:
        url = f"{settings.supabase_url.rstrip('/')}/auth/v1/logout"
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                url,
                headers=_auth_headers(settings.supabase_service_role_key, bearer=token),
            )
    return {"ok": True, "user_id": current_user.id, "message": "Logged out."}


@router.get("/me", response_model=AuthenticatedUser)
async def get_me(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    return current_user
