from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.auth import service
from app.auth.dependencies import CurrentUser, DbSession
from app.auth.schemas import (
    AuthStatus,
    SetupRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _request_meta(request: Request) -> dict[str, str | None]:
    """Return the user agent and client IP for session auditing."""
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip": request.client.host if request.client else None,
    }


@router.get("/status", response_model=AuthStatus)
async def status_endpoint(db: DbSession) -> AuthStatus:
    """Report whether setup is required and whether registration is open."""
    setup_required, registration_open = await service.auth_status(db)
    return AuthStatus(setup_required=setup_required, registration_open=registration_open)


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def setup(data: SetupRequest, request: Request, db: DbSession) -> TokenResponse:
    """Create the first administrator and return a token pair."""
    tokens = await service.setup_admin(
        db, data.email, data.password, data.display_name, **_request_meta(request)
    )
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, db: DbSession) -> UserResponse:
    """Register a regular user when registration is open."""
    user = await service.register_user(db, data.email, data.password, data.display_name)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, request: Request, db: DbSession) -> TokenResponse:
    """Exchange email and password for a token pair."""
    tokens = await service.login_user(db, data.email, data.password, **_request_meta(request))
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post("/token", response_model=TokenResponse)
async def token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: DbSession,
) -> TokenResponse:
    """OAuth2 password-form login for Swagger and CLI clients."""
    tokens = await service.login_user(db, form.username, form.password, **_request_meta(request))
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: TokenRefreshRequest, request: Request, db: DbSession) -> TokenResponse:
    """Rotate a refresh token and return the new pair."""
    tokens = await service.refresh_tokens(db, data.refresh_token, **_request_meta(request))
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: TokenRefreshRequest, db: DbSession) -> Response:
    """Revoke the session family that owns a refresh token."""
    await service.logout(db, data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user: CurrentUser, db: DbSession) -> Response:
    """Revoke every refresh session for the current user."""
    await service.logout_all(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    """Return the authenticated user."""
    return UserResponse.model_validate(user)
