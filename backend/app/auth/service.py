from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshSession, User
from app.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.config import settings
from app.core.errors import AppError

_SETUP_LOCK_KEY = 0x46494E43

SETUP_COMPLETE = "auth.setup_complete"
SETUP_REQUIRED = "auth.setup_required"
REGISTRATION_CLOSED = "auth.registration_closed"
EMAIL_TAKEN = "auth.email_taken"
INVALID_CREDENTIALS = "auth.invalid_credentials"
INACTIVE_USER = "auth.inactive_user"
INVALID_TOKEN = "auth.invalid_token"
MISSING_TOKEN = "auth.missing_token"


def unauthorized(message: str, code: str = INVALID_TOKEN) -> AppError:
    """Build a 401 that keeps the Bearer challenge header."""
    return AppError(code, message, status_code=401, headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True)
class IssuedTokens:
    """Token pair returned after login, setup, or refresh."""

    access_token: str
    refresh_token: str
    expires_in: int


def normalize_email(email: str) -> str:
    """Lower-case and trim an email before storage or lookup."""
    return email.strip().lower()


async def _find_user_by_email(db: AsyncSession, email: str) -> User | None:
    """Look up a user by normalized email."""
    result = await db.execute(select(User).where(User.email == normalize_email(email)))
    return result.scalar_one_or_none()


async def _revoke_family(db: AsyncSession, family_id: uuid.UUID) -> None:
    """Revoke every active session in one rotation family."""
    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.family_id == family_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def count_users(db: AsyncSession) -> int:
    """Return the number of user rows."""
    result = await db.execute(select(func.count()).select_from(User))
    return int(result.scalar_one())


async def auth_status(db: AsyncSession) -> tuple[bool, bool]:
    """Return whether setup is required and whether registration is open."""
    users = await count_users(db)
    return users == 0, settings.ALLOW_REGISTRATION and users > 0


async def setup_admin(
    db: AsyncSession,
    email: str,
    password: str,
    display_name: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> IssuedTokens:
    """Create the first administrator and issue a token pair."""
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SETUP_LOCK_KEY})
    if await count_users(db) > 0:
        raise AppError(SETUP_COMPLETE, "Setup has already been completed", status_code=409)

    user = User(
        email=normalize_email(email),
        password_hash=hash_password(password),
        display_name=display_name,
        is_admin=True,
    )
    db.add(user)
    await db.flush()

    tokens = await issue_tokens(db, user, user_agent=user_agent, ip=ip)
    await db.commit()
    return tokens


async def register_user(
    db: AsyncSession,
    email: str,
    password: str,
    display_name: str,
) -> User:
    """Create a regular user when registration is open."""
    if not settings.ALLOW_REGISTRATION:
        raise AppError(REGISTRATION_CLOSED, "Registration is closed", status_code=403)
    if await count_users(db) == 0:
        raise AppError(SETUP_REQUIRED, "Setup has not been completed", status_code=409)
    if await _find_user_by_email(db, email) is not None:
        raise AppError(EMAIL_TAKEN, "Email is already registered", status_code=409)

    user = User(
        email=normalize_email(email),
        password_hash=hash_password(password),
        display_name=display_name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def login_user(
    db: AsyncSession,
    email: str,
    password: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> IssuedTokens:
    """Verify credentials and issue a token pair."""
    user = await _find_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise unauthorized("Incorrect email or password", code=INVALID_CREDENTIALS)
    if not user.is_active:
        raise unauthorized("User is inactive", code=INACTIVE_USER)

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
) -> IssuedTokens:
    """Insert a refresh session row and return its token pair."""
    refresh_token = generate_refresh_token()
    session = RefreshSession(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_refresh_token(refresh_token),
        expires_at=datetime.now(UTC) + settings.refresh_token_expire,
        user_agent=user_agent[:255] if user_agent else None,
        ip=ip,
    )
    db.add(session)
    await db.flush()

    return IssuedTokens(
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
) -> IssuedTokens:
    """Rotate a refresh token, revoking the family when a retired token is reused."""
    result = await db.execute(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise unauthorized("Invalid or expired token")

    if session.revoked_at is not None:
        await _revoke_family(db, session.family_id)
        await db.commit()
        raise unauthorized("Refresh token reuse detected")

    if session.expires_at <= datetime.now(UTC):
        raise unauthorized("Invalid or expired token")

    user = await db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise unauthorized("Invalid or expired token")

    now = datetime.now(UTC)
    session.revoked_at = now
    session.last_used_at = now
    tokens = await issue_tokens(db, user, family_id=session.family_id, user_agent=user_agent, ip=ip)
    await db.commit()
    return tokens


async def logout(db: AsyncSession, refresh_token: str) -> None:
    """Revoke the family that owns a refresh token, if the token exists."""
    result = await db.execute(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
    )
    session = result.scalar_one_or_none()
    if session is None:
        return
    await _revoke_family(db, session.family_id)
    await db.commit()


async def logout_all(db: AsyncSession, user: User) -> None:
    """Revoke every active refresh session for a user."""
    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
