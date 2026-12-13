from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Password = Annotated[str, Field(min_length=8, max_length=128, description="Plain password.")]
DisplayName = Annotated[str, Field(min_length=1, max_length=100, description="Shown in the app.")]


class SetupRequest(BaseModel):
    """First-run admin credentials."""

    email: EmailStr
    password: Password
    display_name: DisplayName


class UserCreate(BaseModel):
    """Registration payload when registration is enabled."""

    email: EmailStr
    password: Password
    display_name: DisplayName


class UserLogin(BaseModel):
    """Email and password login payload."""

    email: EmailStr
    password: str


class TokenRefreshRequest(BaseModel):
    """Refresh token exchange payload."""

    refresh_token: str = Field(description="Opaque token returned by login or refresh.")


class TokenResponse(BaseModel):
    """Issued access and refresh tokens."""

    access_token: str = Field(description="Short-lived bearer token.")
    refresh_token: str = Field(description="Opaque token used to rotate the pair.")
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds.")


class UserResponse(BaseModel):
    """Public user fields."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    is_admin: bool
    created_at: datetime
    updated_at: datetime


class AuthStatus(BaseModel):
    """Whether the instance needs setup and whether registration is open."""

    setup_required: bool
    registration_open: bool
