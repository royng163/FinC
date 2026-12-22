from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from tests.ledger_support import (
    bearer,
    create_account,
    create_book,
    create_category,
    create_user_tokens,
    setup_admin,
)

pytestmark = pytest.mark.integration


async def test_book_create_list_isolation_and_idempotency(
    client: AsyncClient,
    app: Any,
) -> None:
    """Books are private to members and duplicate UUIDs are idempotent."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    admin = (await client.get("/api/v1/auth/me", headers=headers)).json()
    fixed_id = str(uuid.uuid4())
    created = await client.post(
        "/api/v1/books",
        headers=headers,
        json={"id": fixed_id, "name": "Household", "base_currency": "USD"},
    )
    assert created.status_code == 201, created.text
    assert created.headers["Location"] == f"/api/v1/books/{fixed_id}"
    assert created.json()["owner_id"] == admin["id"]

    repeated = await client.post(
        "/api/v1/books",
        headers=headers,
        json={"id": fixed_id, "name": "Different", "base_currency": "EUR"},
    )
    assert repeated.status_code == 200
    assert repeated.json()["id"] == fixed_id
    assert repeated.json()["name"] == "Household"

    listed = await client.get("/api/v1/books", headers=headers)
    assert [item["id"] for item in listed.json()["items"]] == [fixed_id]

    other_headers = await create_user_tokens(client, app, "second@example.com")
    assert (await client.get("/api/v1/books", headers=other_headers)).json()["items"] == []
    foreign = await client.get(f"/api/v1/books/{fixed_id}", headers=other_headers)
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "book.not_found"
    foreign_category = await client.post(
        f"/api/v1/books/{fixed_id}/categories",
        headers=other_headers,
        json={"name": "Food", "type": "expense"},
    )
    assert foreign_category.status_code == 404


async def test_books_members_roles_and_archive(client: AsyncClient, app: Any) -> None:
    """Book roles control writes, owners manage members, and archives reject writes."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    admin = (await client.get("/api/v1/auth/me", headers=headers)).json()
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]

    viewer_headers = await create_user_tokens(client, app, "viewer@example.com")
    viewer = (await client.get("/api/v1/auth/me", headers=viewer_headers)).json()
    editor_headers = await create_user_tokens(client, app, "editor@example.com")
    editor = (await client.get("/api/v1/auth/me", headers=editor_headers)).json()

    added_viewer = await client.post(
        f"/api/v1/books/{book_id}/members",
        headers=headers,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert added_viewer.status_code == 201, added_viewer.text
    assert added_viewer.json()["user_id"] == viewer["id"]
    duplicate = await client.post(
        f"/api/v1/books/{book_id}/members",
        headers=headers,
        json={"email": "viewer@example.com", "role": "editor"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "book.member_exists"

    read = await client.get(f"/api/v1/books/{book_id}", headers=viewer_headers)
    assert read.status_code == 200
    members = await client.get(f"/api/v1/books/{book_id}/members", headers=viewer_headers)
    assert {item["user_id"] for item in members.json()["items"]} == {viewer["id"], admin["id"]}
    forbidden = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=viewer_headers,
        json={"name": "Food", "type": "expense"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "book.forbidden"

    added_editor = await client.post(
        f"/api/v1/books/{book_id}/members",
        headers=headers,
        json={"email": "editor@example.com"},
    )
    assert added_editor.status_code == 201
    editor_category = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=editor_headers,
        json={"name": "Food", "type": "expense"},
    )
    assert editor_category.status_code == 201, editor_category.text

    promoted = await client.patch(
        f"/api/v1/books/{book_id}/members/{viewer['id']}",
        headers=headers,
        json={"role": "editor"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "editor"
    owner_role_change = await client.patch(
        f"/api/v1/books/{book_id}/members/{admin['id']}",
        headers=headers,
        json={"role": "viewer"},
    )
    assert owner_role_change.status_code == 422
    assert owner_role_change.json()["error"]["code"] == "book.member_role_invalid"
    remove_owner = await client.delete(
        f"/api/v1/books/{book_id}/members/{admin['id']}",
        headers=headers,
    )
    assert remove_owner.status_code == 422

    removed = await client.delete(
        f"/api/v1/books/{book_id}/members/{editor['id']}",
        headers=headers,
    )
    assert removed.status_code == 204
    removed_read = await client.get(f"/api/v1/books/{book_id}", headers=editor_headers)
    assert removed_read.status_code == 404

    archived = await client.delete(f"/api/v1/books/{book_id}", headers=headers)
    assert archived.status_code == 204
    detail = await client.get(f"/api/v1/books/{book_id}", headers=headers)
    assert detail.json()["archived_at"] is not None
    after_archive = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Travel", "type": "expense"},
    )
    assert after_archive.status_code == 409
    assert after_archive.json()["error"]["code"] == "book.archived"
    repeated = await client.delete(f"/api/v1/books/{book_id}", headers=headers)
    assert repeated.status_code == 204


async def test_private_accounts_scope_currency_and_hierarchy(
    client: AsyncClient,
    app: Any,
) -> None:
    """Private accounts enforce ownership, currency, hierarchy, and archive rules."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])

    missing_currency = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Bank", "type": "asset"},
    )
    assert missing_currency.status_code == 422
    assert missing_currency.json()["error"]["code"] == "ledger.account_currency_required"

    unknown_currency = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Bank", "type": "asset", "currency": "ZZZ"},
    )
    assert unknown_currency.status_code == 422
    assert unknown_currency.json()["error"]["code"] == "ledger.currency_invalid"

    category_type = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Food", "type": "expense"},
    )
    assert category_type.status_code == 422
    assert category_type.json()["error"]["code"] == "ledger.account_type_invalid"

    bank = await create_account(client, headers, name="Bank", account_type="asset", currency="USD")
    btc = await create_account(
        client, headers, name="Bitcoin", account_type="asset", currency="BTC"
    )
    assert btc["currency"] == "BTC"
    eth = await create_account(
        client,
        headers,
        name="Ethereum",
        account_type="asset",
        currency="ETH",
    )
    assert eth["currency"] == "ETH"
    duplicate = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Bank", "type": "asset", "currency": "USD"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ledger.account_exists"

    mismatched_parent = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Child", "type": "liability", "currency": "USD", "parent_id": bank["id"]},
    )
    assert mismatched_parent.status_code == 422
    assert mismatched_parent.json()["error"]["code"] == "ledger.account_type_mismatch"
    child = await create_account(
        client,
        headers,
        name="Savings",
        account_type="asset",
        currency="USD",
        parent_id=bank["id"],
    )
    cycle = await client.patch(
        f"/api/v1/accounts/{bank['id']}",
        headers=headers,
        json={"parent_id": child["id"]},
    )
    assert cycle.status_code == 422
    assert cycle.json()["error"]["code"] == "ledger.account_parent_invalid"

    other_headers = await create_user_tokens(client, app, "second@example.com")
    assert (await client.get("/api/v1/accounts", headers=other_headers)).json()["items"] == []
    foreign_get = await client.get(f"/api/v1/accounts/{bank['id']}", headers=other_headers)
    assert foreign_get.status_code == 404
    assert foreign_get.json()["error"]["code"] == "ledger.account_not_found"
    foreign_create = await client.post(
        "/api/v1/accounts",
        headers=other_headers,
        json={"id": bank["id"], "name": "Other", "type": "asset", "currency": "USD"},
    )
    assert foreign_create.status_code == 409
    assert foreign_create.json()["error"]["code"] == "ledger.account_id_conflict"

    archived = await client.delete(f"/api/v1/accounts/{bank['id']}", headers=headers)
    assert archived.status_code == 204
    active = await client.get("/api/v1/accounts", headers=headers)
    assert bank["id"] not in [item["id"] for item in active.json()["items"]]
    with_archived = await client.get("/api/v1/accounts?archived=true", headers=headers)
    assert bank["id"] in [item["id"] for item in with_archived.json()["items"]]
    archived_detail = await client.get(f"/api/v1/accounts/{bank['id']}", headers=headers)
    assert archived_detail.status_code == 200
    archived_patch = await client.patch(
        f"/api/v1/accounts/{bank['id']}",
        headers=headers,
        json={"name": "Renamed"},
    )
    assert archived_patch.status_code == 409
    assert archived_patch.json()["error"]["code"] == "ledger.account_archived"


async def test_book_categories_scope_and_validation(client: AsyncClient, app: Any) -> None:
    """Categories belong to one book, reject balance types, and require book membership."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    book = await create_book(client, headers, currency="USD")
    other_book = await create_book(client, headers, name="Travel", currency="EUR")
    book_id = book["id"]
    other_book_id = other_book["id"]

    bank_type = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Bank", "type": "asset"},
    )
    assert bank_type.status_code == 422
    assert bank_type.json()["error"]["code"] == "ledger.account_type_invalid"
    with_currency = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Food", "type": "expense", "currency": "USD"},
    )
    assert with_currency.status_code == 422
    assert with_currency.json()["error"]["code"] == "ledger.account_currency_forbidden"

    food = await create_category(client, headers, book_id, name="Food", category_type="expense")
    assert food["book_id"] == book_id and food["user_id"] is None
    child = await create_category(
        client,
        headers,
        book_id,
        name="Groceries",
        category_type="expense",
        parent_id=food["id"],
    )
    duplicate = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Food", "type": "expense"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ledger.account_exists"
    mismatch = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Salary", "type": "income", "parent_id": food["id"]},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "ledger.account_type_mismatch"
    cycle = await client.patch(
        f"/api/v1/books/{book_id}/categories/{food['id']}",
        headers=headers,
        json={"parent_id": child["id"]},
    )
    assert cycle.status_code == 422
    same_name_other_book = await create_category(
        client, headers, other_book_id, name="Food", category_type="expense"
    )
    assert same_name_other_book["id"] != food["id"]
    cross_book_parent = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=headers,
        json={"name": "Other", "type": "expense", "parent_id": same_name_other_book["id"]},
    )
    assert cross_book_parent.status_code == 422
    assert cross_book_parent.json()["error"]["code"] == "ledger.account_parent_invalid"
    foreign_category = await client.get(
        f"/api/v1/books/{book_id}/categories/{same_name_other_book['id']}",
        headers=headers,
    )
    assert foreign_category.status_code == 404

    viewer_headers = await create_user_tokens(client, app, "viewer@example.com")
    await client.post(
        f"/api/v1/books/{book_id}/members",
        headers=headers,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    viewer_list = await client.get(f"/api/v1/books/{book_id}/categories", headers=viewer_headers)
    assert viewer_list.status_code == 200
    assert food["id"] in [item["id"] for item in viewer_list.json()["items"]]
    viewer_write = await client.post(
        f"/api/v1/books/{book_id}/categories",
        headers=viewer_headers,
        json={"name": "Travel", "type": "expense"},
    )
    assert viewer_write.status_code == 403
    assert viewer_write.json()["error"]["code"] == "book.forbidden"

    archived = await client.delete(
        f"/api/v1/books/{book_id}/categories/{food['id']}", headers=headers
    )
    assert archived.status_code == 204
    active = await client.get(f"/api/v1/books/{book_id}/categories", headers=headers)
    assert food["id"] not in [item["id"] for item in active.json()["items"]]
