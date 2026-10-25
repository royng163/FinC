from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.auth.schemas import UserCreate
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    decode_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)


def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    token = create_access_token(user_id, session_id)
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["sid"] == str(session_id)
    assert payload["type"] == "access"


def test_invalid_token_is_domain_error() -> None:
    with pytest.raises(AppError) as exc_info:
        decode_token("not-a-token")
    assert exc_info.value.code == "auth.invalid_token"
    assert exc_info.value.status_code == 401


def test_refresh_token_is_random_and_hashed() -> None:
    first = generate_refresh_token()
    second = generate_refresh_token()
    assert first != second
    assert hash_refresh_token(first) == hash_refresh_token(first)
    assert len(hash_refresh_token(first)) == 64


def test_password_policy_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        UserCreate(email="user@example.com", password="short", display_name="User")


def test_production_rejects_default_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(ENV="production", JWT_SECRET_KEY="dev-only-change-me-please-use-32-bytes")


def test_cors_rejects_wildcard() -> None:
    with pytest.raises(ValidationError):
        Settings(ENV="test", CORS_ORIGINS="*")
