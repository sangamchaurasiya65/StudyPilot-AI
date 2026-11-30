from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AuthenticatedUser(BaseModel):
    id: str
    email: str = ""
    full_name: str = ""


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class AuthSessionResponse(BaseModel):
    user: AuthenticatedUser
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expires_in: Optional[int] = None
    requires_email_confirmation: bool = False
    message: str = "Authenticated"


class UserProfile(BaseModel):
    id: str
    email: str = ""
    full_name: str = ""
    study_focus: str = ""
    default_require_approval: bool = False
    default_max_steps: int = 12
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    study_focus: Optional[str] = Field(default=None, max_length=300)
    default_require_approval: Optional[bool] = None
    default_max_steps: Optional[int] = Field(default=None, ge=2, le=25)
