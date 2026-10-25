from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service
from app.auth.models import User
from app.auth.schemas import (
    AuthStatus,
    SetupRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.core.database import get_db
from app.core.security import get_current_user

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def _request_meta(request: Request) -> dict[str, str | None]:
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip": request.client.host if request.client else None,
    }


@router.get("/status", response_model=AuthStatus)
async def status_endpoint(db: DbSession) -> AuthStatus:
    setup_required, registration_open = await service.auth_status(db)
    return AuthStatus(
        setup_required=setup_required,
        registration_open=registration_open,
    )


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def setup(
    data: SetupRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    return await service.setup_admin(db, data, **_request_meta(request))


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, db: DbSession) -> UserResponse:
    user = await service.register_user(db, data)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, request: Request, db: DbSession) -> TokenResponse:
    return await service.login_user(
        db,
        data.email,
        data.password,
        **_request_meta(request),
    )


@router.post("/token", response_model=TokenResponse)
async def token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: DbSession,
) -> TokenResponse:
    return await service.login_user(
        db,
        form.username,
        form.password,
        **_request_meta(request),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    data: TokenRefreshRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    return await service.refresh_tokens(
        db,
        data.refresh_token,
        **_request_meta(request),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: TokenRefreshRequest, db: DbSession) -> Response:
    await service.logout(db, data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user: CurrentUser, db: DbSession) -> Response:
    await service.logout_all(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)
