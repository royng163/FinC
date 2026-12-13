from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.errors import AppError

PASSWORD_HASH = PasswordHash.recommended()
REFRESH_TOKEN_BYTES = 48


@dataclass(frozen=True)
class AccessToken:
    """Decoded access token claims that identify the caller and session."""

    user_id: uuid.UUID
    session_id: uuid.UUID


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""
    return PASSWORD_HASH.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against its stored hash."""
    return PASSWORD_HASH.verify(password, password_hash)


def generate_refresh_token() -> str:
    """Return a new opaque refresh token."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hex digest stored for a refresh token."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    """Sign a short-lived access token bound to one session."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": now,
        "exp": now + settings.access_token_expire,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> AccessToken:
    """Decode an access token, raising the auth error when it is invalid or expired."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            # Expiry uses exp; iat is informational and may be ahead after a clock adjustment.
            options={"require": ["sub", "sid", "iat", "exp", "jti"], "verify_iat": False},
        )
        return AccessToken(uuid.UUID(payload["sub"]), uuid.UUID(payload["sid"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError("auth.invalid_token", "Invalid or expired token", status_code=401) from exc
