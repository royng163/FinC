from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.security import (
    AccessToken,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.config import settings
from app.core.errors import AppError


def test_password_hash_round_trip() -> None:
    """A correct password verifies and a wrong one does not."""
    hashed = hash_password("correct horse battery staple")

    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)


def test_access_token_round_trip() -> None:
    """Decoding returns the user and session that were signed."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    claims = decode_access_token(create_access_token(user_id, session_id))

    assert claims == AccessToken(user_id=user_id, session_id=session_id)


def test_expired_token_is_rejected() -> None:
    """An expired token raises the auth error."""
    issued = datetime.now(UTC) - timedelta(hours=1)
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "sid": str(uuid.uuid4()),
            "iat": issued,
            "exp": issued,
            "jti": uuid.uuid4().hex,
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AppError) as exc_info:
        decode_access_token(token)

    assert exc_info.value.code == "auth.invalid_token"


def test_malformed_token_is_rejected() -> None:
    """A random string raises the auth error."""
    with pytest.raises(AppError) as exc_info:
        decode_access_token("not-a-token")

    assert exc_info.value.code == "auth.invalid_token"


def test_token_without_required_claims_is_rejected() -> None:
    """A token missing sid fails instead of producing an incomplete identity."""
    token = jwt.encode(
        {"sub": str(uuid.uuid4())},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AppError):
        decode_access_token(token)


def test_refresh_tokens_are_random_and_hashed() -> None:
    """Each refresh token differs and hashes to a 64-character digest."""
    first = generate_refresh_token()
    second = generate_refresh_token()

    assert first != second
    assert len(hash_refresh_token(first)) == 64
    assert hash_refresh_token(first) != first
