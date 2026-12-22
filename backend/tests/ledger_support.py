from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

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


async def create_user_tokens(
    client: AsyncClient,
    app: Any,
    email: str,
) -> dict[str, str]:
    """Insert a second user and log in through the API."""
    from app.auth.models import User
    from app.auth.security import hash_password

    session_factory = async_sessionmaker(app.state.test_engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add(
            User(
                email=email,
                password_hash=hash_password("another password"),
                display_name="Second",
            )
        )
        await session.commit()

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "another password"},
    )
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


async def create_book(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str = "Household",
    currency: str | None = None,
) -> dict[str, Any]:
    """Create a book and return its JSON."""
    payload: dict[str, Any] = {"name": name}
    if currency is not None:
        payload["base_currency"] = currency
    response = await client.post("/api/v1/books", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def create_account(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str,
    account_type: str,
    currency: str | None = None,
    parent_id: str | None = None,
) -> dict[str, Any]:
    """Create a private account and return its JSON."""
    payload: dict[str, Any] = {"name": name, "type": account_type}
    if currency is not None:
        payload["currency"] = currency
    if parent_id is not None:
        payload["parent_id"] = parent_id
    response = await client.post("/api/v1/accounts", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def create_category(
    client: AsyncClient,
    headers: dict[str, str],
    book_id: str,
    *,
    name: str,
    category_type: str,
    parent_id: str | None = None,
) -> dict[str, Any]:
    """Create a book category and return its JSON."""
    payload: dict[str, Any] = {"name": name, "type": category_type}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    response = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json=payload,
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def create_tag(
    client: AsyncClient,
    headers: dict[str, str],
    book_id: str,
    *,
    name: str,
    color: str | None = None,
) -> dict[str, Any]:
    """Create a book tag and return its JSON."""
    payload: dict[str, Any] = {"name": name}
    if color is not None:
        payload["color"] = color
    response = await client.post(
        f"/api/v1/books/{book_id}/tags",
        headers=headers,
        json=payload,
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def post_transaction(
    client: AsyncClient,
    headers: dict[str, str],
    book_id: str,
    payload: dict[str, Any],
) -> Any:
    """Post a transaction and return the raw response."""
    return await client.post(
        f"/api/v1/books/{book_id}/transactions",
        headers=headers,
        json=payload,
    )
