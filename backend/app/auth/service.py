from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshSession, User
from app.auth.schemas import SetupRequest, TokenResponse, UserCreate
from app.core.config import settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    ensure_utc,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)

_SETUP_LOCK_KEY = 872341


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def count_users(db: AsyncSession) -> int:
    result = await db.execute(select(func.count()).select_from(User))
    return int(result.scalar_one())


async def auth_status(db: AsyncSession) -> tuple[bool, bool]:
    users = await count_users(db)
    return users == 0, settings.ALLOW_REGISTRATION and users > 0


async def setup_admin(
    db: AsyncSession,
    data: SetupRequest,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenResponse:
    # Serialize first-run setup so two concurrent requests cannot both create an admin.
    # SQLite is only used for local smoke tests; PostgreSQL is the production database.
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SETUP_LOCK_KEY})
    if await count_users(db) > 0:
        raise AppError(
            "auth.setup_complete",
            "Setup has already been completed",
            status_code=409,
        )

    user = User(
        email=normalize_email(data.email),
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        is_admin=True,
    )
    db.add(user)
    await db.flush()

    tokens = await issue_tokens(db, user, user_agent=user_agent, ip=ip)
    await db.commit()
    return tokens


async def register_user(db: AsyncSession, data: UserCreate) -> User:
    if not settings.ALLOW_REGISTRATION:
        raise AppError(
            "auth.registration_closed",
            "Registration is closed",
            status_code=403,
        )
    if await count_users(db) == 0:
        raise AppError(
            "auth.setup_required",
            "Setup must be completed before registration",
            status_code=409,
        )

    email = normalize_email(data.email)
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise AppError(
            "auth.email_taken",
            "Email already registered",
            status_code=409,
        )

    user = User(
        email=email,
        password_hash=hash_password(data.password),
        display_name=data.display_name,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            "auth.email_taken",
            "Email already registered",
            status_code=409,
        ) from exc
    await db.refresh(user)
    return user


async def login_user(
    db: AsyncSession,
    email: str,
    password: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == normalize_email(email)))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(
            "auth.invalid_credentials",
            "Incorrect email or password",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise AppError(
            "auth.inactive_user",
            "User is inactive",
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    tokens = await issue_tokens(db, user, user_agent=user_agent, ip=ip)
    await db.commit()
    return tokens


async def issue_tokens(
    db: AsyncSession,
    user: User,
    *,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenResponse:
    now = datetime.now(UTC)
    refresh_token = generate_refresh_token()
    session = RefreshSession(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_refresh_token(refresh_token),
        expires_at=now + settings.refresh_token_expire,
        user_agent=user_agent[:255] if user_agent else None,
        ip=ip,
    )
    db.add(session)
    await db.flush()

    return TokenResponse(
        access_token=create_access_token(user.id, session.id),
        refresh_token=refresh_token,
        expires_in=int(settings.access_token_expire.total_seconds()),
    )


async def refresh_tokens(
    db: AsyncSession,
    refresh_token: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> TokenResponse:
    token_hash = hash_refresh_token(refresh_token)
    result = await db.execute(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
    session = result.scalar_one_or_none()
    if session is None:
        raise AppError(
            "auth.invalid_refresh_token",
            "Invalid refresh token",
            status_code=401,
        )

    now = datetime.now(UTC)
    if session.revoked_at is not None:
        # A revoked token being reused means the token family is compromised.
        await db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.family_id == session.family_id, RefreshSession.revoked_at.is_(None)
            )
            .values(revoked_at=now)
        )
        await db.commit()
        raise AppError(
            "auth.refresh_reuse_detected",
            "Refresh token reuse detected",
            status_code=401,
        )
    if ensure_utc(session.expires_at) <= now:
        raise AppError(
            "auth.refresh_expired",
            "Refresh token expired",
            status_code=401,
        )

    user = await db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AppError(
            "auth.inactive_user",
            "User is inactive",
            status_code=401,
        )

    session.revoked_at = now
    session.last_used_at = now
    tokens = await issue_tokens(
        db,
        user,
        family_id=session.family_id,
        user_agent=user_agent,
        ip=ip,
    )
    await db.commit()
    return tokens


async def logout(db: AsyncSession, refresh_token: str) -> None:
    token_hash = hash_refresh_token(refresh_token)
    result = await db.execute(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
    session = result.scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        await db.commit()


async def logout_all(db: AsyncSession, user: User) -> None:
    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
