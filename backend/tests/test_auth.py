from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.integration

SETUP = {
    "email": "admin@example.com",
    "password": "correct horse battery staple",
    "display_name": "Admin",
}


def bearer(token: str) -> dict[str, str]:
    """Return an Authorization header for an access token."""
    return {"Authorization": f"Bearer {token}"}


async def setup_admin(client: AsyncClient) -> dict[str, Any]:
    """Run first-run setup and return the token pair."""
    response = await client.post("/api/v1/auth/setup", json=SETUP)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def test_status_requires_setup(client: AsyncClient) -> None:
    """A fresh instance reports that setup is required."""
    response = await client.get("/api/v1/auth/status")

    assert response.status_code == 200
    assert response.json() == {"setup_required": True, "registration_open": False}


async def test_setup_creates_admin_and_cannot_run_twice(client: AsyncClient) -> None:
    """Setup returns a token pair, and a second attempt conflicts."""
    tokens = await setup_admin(client)

    me = await client.get("/api/v1/auth/me", headers=bearer(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == SETUP["email"]
    assert me.json()["is_admin"] is True

    again = await client.post("/api/v1/auth/setup", json=SETUP)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "auth.setup_complete"


async def test_login_rejects_wrong_password(client: AsyncClient) -> None:
    """A wrong password returns 401 with the credentials code."""
    await setup_admin(client)

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": SETUP["email"], "password": "wrong password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.invalid_credentials"


async def test_me_requires_a_token(client: AsyncClient) -> None:
    """The profile endpoint rejects a missing token."""
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.missing_token"


async def test_registration_is_closed_by_default(client: AsyncClient) -> None:
    """Registration is refused while ALLOW_REGISTRATION is false."""
    await setup_admin(client)

    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "second@example.com",
            "password": "another password",
            "display_name": "Second",
        },
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "auth.registration_closed"


async def test_refresh_rotates_and_reuse_revokes_the_family(client: AsyncClient) -> None:
    """A rotated token is replaced, and replaying the old one revokes the new one."""
    tokens = await setup_admin(client)

    rotated_response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert rotated_response.status_code == 200
    rotated = rotated_response.json()
    assert rotated["refresh_token"] != tokens["refresh_token"]

    reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "auth.invalid_token"

    after_reuse = await client.get("/api/v1/auth/me", headers=bearer(rotated["access_token"]))
    assert after_reuse.status_code == 401


async def test_logout_revokes_the_access_token(client: AsyncClient) -> None:
    """Logging out ends the session behind the current access token."""
    tokens = await setup_admin(client)

    response = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 204

    me = await client.get("/api/v1/auth/me", headers=bearer(tokens["access_token"]))
    assert me.status_code == 401


async def test_logout_all_revokes_every_family(client: AsyncClient) -> None:
    """Logging out everywhere invalidates both devices."""
    first = await setup_admin(client)
    second_response = await client.post(
        "/api/v1/auth/login",
        json={"email": SETUP["email"], "password": SETUP["password"]},
    )
    assert second_response.status_code == 200
    second = second_response.json()

    response = await client.post("/api/v1/auth/logout-all", headers=bearer(first["access_token"]))
    assert response.status_code == 204

    for token in (first["access_token"], second["access_token"]):
        me = await client.get("/api/v1/auth/me", headers=bearer(token))
        assert me.status_code == 401
