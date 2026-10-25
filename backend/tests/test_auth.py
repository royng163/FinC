from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from app.core.config import settings

pytestmark = pytest.mark.integration

SETUP = {
    "email": "owner@example.com",
    "password": "correct horse battery",
    "display_name": "Owner",
}


async def setup_admin(client: AsyncClient) -> dict[str, Any]:
    response = await client.post("/api/v1/auth/setup", json=SETUP)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_status_before_setup(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/status")
    assert response.status_code == 200
    assert response.json() == {"setup_required": True, "registration_open": False}


async def test_setup_creates_admin_and_returns_tokens(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["expires_in"] == 900

    status_response = await client.get("/api/v1/auth/status")
    assert status_response.json()["setup_required"] is False


async def test_setup_cannot_run_twice(client: AsyncClient) -> None:
    await setup_admin(client)
    response = await client.post("/api/v1/auth/setup", json=SETUP)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "auth.setup_complete"


async def test_register_is_closed_by_default(client: AsyncClient) -> None:
    await setup_admin(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@example.com",
            "password": "another password",
            "display_name": "Other",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "auth.registration_closed"


async def test_register_requires_setup_when_enabled(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ALLOW_REGISTRATION", True)
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@example.com",
            "password": "another password",
            "display_name": "Other",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "auth.setup_required"


async def test_register_when_enabled(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    await setup_admin(client)
    monkeypatch.setattr(settings, "ALLOW_REGISTRATION", True)
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Other@Example.com",
            "password": "another password",
            "display_name": "Other",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["email"] == "other@example.com"
    assert response.json()["is_admin"] is False

    duplicate = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@example.com",
            "password": "another password",
            "display_name": "Other",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "auth.email_taken"


async def test_me_requires_bearer_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_me_returns_current_user(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    response = await client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert response.status_code == 200
    assert response.json()["email"] == "owner@example.com"
    assert response.json()["is_admin"] is True


async def test_login_success_and_failure(client: AsyncClient) -> None:
    await setup_admin(client)

    success = await client.post(
        "/api/v1/auth/login",
        json={"email": "OWNER@example.com", "password": SETUP["password"]},
    )
    assert success.status_code == 200
    assert success.json()["access_token"]

    failure = await client.post(
        "/api/v1/auth/login",
        json={"email": SETUP["email"], "password": "wrong password"},
    )
    assert failure.status_code == 401
    assert failure.json()["error"]["code"] == "auth.invalid_credentials"


async def test_token_form_endpoint(client: AsyncClient) -> None:
    await setup_admin(client)
    response = await client.post(
        "/api/v1/auth/token",
        data={"username": SETUP["email"], "password": SETUP["password"]},
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_refresh_rotation_and_reuse_detection(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    first_refresh = tokens["refresh_token"]

    rotated = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert rotated.status_code == 200
    second_refresh = rotated.json()["refresh_token"]
    assert second_refresh != first_refresh

    reuse = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "auth.refresh_reuse_detected"

    family_revoked = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert family_revoked.status_code == 401


async def test_refresh_rejects_access_token(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["access_token"]},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.invalid_refresh_token"


async def test_logout_revokes_refresh_token(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    logout = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout.status_code == 204

    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh.status_code == 401


async def test_logout_all_invalidates_access_token(client: AsyncClient) -> None:
    tokens = await setup_admin(client)
    response = await client.post("/api/v1/auth/logout-all", headers=bearer(tokens))
    assert response.status_code == 204

    me = await client.get("/api/v1/auth/me", headers=bearer(tokens))
    assert me.status_code == 401

    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh.status_code == 401


async def test_short_password_is_validation_error(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "short", "display_name": "Owner"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
