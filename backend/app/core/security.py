from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshSession, User
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AppError

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def ensure_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; PostgreSQL returns aware ones."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "iat": now,
        "exp": now + settings.access_token_expire,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub", "sid", "type"]},
        )
        return payload
    except jwt.PyJWTError as exc:
        raise AppError(
            "auth.invalid_token",
            "Invalid or expired token",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise AppError(
            "auth.invalid_token_type",
            "Invalid token type",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = uuid.UUID(str(payload["sub"]))
        session_id = uuid.UUID(str(payload["sid"]))
    except (KeyError, ValueError) as exc:
        raise AppError(
            "auth.invalid_token_payload",
            "Invalid token payload",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    session = await db.get(RefreshSession, session_id)
    now = datetime.now(UTC)
    if session is None or session.user_id != user_id:
        raise AppError(
            "auth.session_not_found",
            "Session not found",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if session.revoked_at is not None or ensure_utc(session.expires_at) <= now:
        raise AppError(
            "auth.session_expired",
            "Session expired",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(
            "auth.user_inactive",
            "User not found or inactive",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
