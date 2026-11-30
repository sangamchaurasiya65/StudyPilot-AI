from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.database.supabase_client import get_supabase_client
from app.models.auth import AuthenticatedUser, UserProfile, UserProfileUpdate

router = APIRouter(prefix="/api/profile", tags=["Profile"])


@router.get("", response_model=UserProfile)
async def get_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> UserProfile:
    client = get_supabase_client()
    resp = (
        client.table("user_profiles")
        .select("*")
        .eq("id", current_user.id)
        .limit(1)
        .execute()
    )
    if resp.data:
        return UserProfile(**resp.data[0])

    # Auto-create profile row on first access if absent
    row = {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
    }
    created = client.table("user_profiles").insert(row).execute()
    return UserProfile(**(created.data[0] if created.data else row))


@router.patch("", response_model=UserProfile)
async def update_profile(
    payload: UserProfileUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> UserProfile:
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No profile fields provided to update.")

    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    client = get_supabase_client()
    resp = (
        client.table("user_profiles")
        .update(updates)
        .eq("id", current_user.id)
        .execute()
    )
    if not resp.data:
        row = {"id": current_user.id, "email": current_user.email, **updates}
        created = client.table("user_profiles").insert(row).execute()
        return UserProfile(**(created.data[0] if created.data else row))
    return UserProfile(**resp.data[0])
