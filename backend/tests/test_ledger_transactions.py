from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.ledger_support import (
    bearer,
    create_account,
    create_book,
    create_category,
    create_tag,
    create_user_tokens,
    post_transaction,
    setup_admin,
)

pytestmark = pytest.mark.integration


async def test_transaction_balance_idempotency_crypto_and_pagination(
    client: AsyncClient,
) -> None:
    """Transactions enforce balance, currency precision, idempotency, and pagination."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    admin = (await client.get("/api/v1/auth/me", headers=headers)).json()
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]
    bank = await create_account(client, headers, name="Bank", account_type="asset", currency="USD")
    eur = await create_account(
        client, headers, name="Euro Bank", account_type="asset", currency="EUR"
    )
    btc = await create_account(
        client, headers, name="Bitcoin", account_type="asset", currency="BTC"
    )
    food = await create_category(client, headers, book_id, name="Food", category_type="expense")

    unbalanced = await post_transaction(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Lunch",
            "postings": [
                {"account_id": bank["id"], "amount": "-10.00"},
                {"account_id": food["id"], "amount": "9.00"},
            ],
        },
    )
    assert unbalanced.status_code == 422
    assert unbalanced.json()["error"]["code"] == "ledger.unbalanced"

    expense_id = str(uuid.uuid4())
    payload = {
        "id": expense_id,
        "date": "2026-01-31",
        "description": "Lunch",
        "postings": [
            {"account_id": bank["id"], "amount": "-10.00"},
            {"account_id": food["id"], "amount": "10.00"},
        ],
    }
    created = await post_transaction(client, headers, book_id, payload)
    assert created.status_code == 201, created.text
    assert created.headers["Location"] == (f"/api/v1/books/{book_id}/transactions/{expense_id}")
    body = created.json()
    assert sum(Decimal(p["base_amount"]) for p in body["postings"]) == Decimal("0")
    assert all(isinstance(p["amount"], str) for p in body["postings"])
    assert body["created_by_user_id"] == admin["id"]
    repeated = await post_transaction(client, headers, book_id, payload)
    assert repeated.status_code == 200
    assert repeated.json()["id"] == expense_id

    transfer = await post_transaction(
        client,
        headers,
        book_id,
        {
            "date": "2026-02-01",
            "description": "Convert",
            "kind": "transfer",
            "postings": [
                {"account_id": bank["id"], "amount": "-100.00", "fx_rate": "1"},
                {"account_id": eur["id"], "amount": "85.00", "fx_rate": "1.1764705882"},
            ],
        },
    )
    assert transfer.status_code == 201, transfer.text
    transfer_base = [Decimal(p["base_amount"]) for p in transfer.json()["postings"]]
    assert sorted(transfer_base) == [Decimal("-100.00"), Decimal("100.00")]

    crypto = await post_transaction(
        client,
        headers,
        book_id,
        {
            "date": "2026-02-02",
            "description": "Buy bitcoin unit",
            "postings": [
                {
                    "account_id": btc["id"],
                    "amount": "-0.00000001",
                    "fx_rate": "10000000000",
                },
                {
                    "account_id": food["id"],
                    "amount": "0.00000001",
                    "currency": "BTC",
                    "fx_rate": "10000000000",
                },
            ],
        },
    )
    assert crypto.status_code == 201, crypto.text
    crypto_amounts = {p["amount"] for p in crypto.json()["postings"]}
    assert crypto_amounts == {"-0.00000001", "0.00000001"}
    assert {Decimal(p["base_amount"]) for p in crypto.json()["postings"]} == {
        Decimal("-100.00"),
        Decimal("100.00"),
    }

    for day in ("2026-03-01", "2026-03-02"):
        extra = await post_transaction(
            client,
            headers,
            book_id,
            {
                "date": day,
                "description": f"Day {day}",
                "postings": [
                    {"account_id": bank["id"], "amount": "-1.00"},
                    {"account_id": food["id"], "amount": "1.00"},
                ],
            },
        )
        assert extra.status_code == 201, extra.text

    first_page = await client.get(f"/api/v1/books/{book_id}/transactions?limit=2", headers=headers)
    assert first_page.status_code == 200
    first_body = first_page.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"] is not None
    second_page = await client.get(
        f"/api/v1/books/{book_id}/transactions?limit=2&cursor={first_body['next_cursor']}",
        headers=headers,
    )
    assert second_page.status_code == 200
    second_body = second_page.json()
    assert len(second_body["items"]) == 2
    assert second_body["items"][0]["id"] not in [item["id"] for item in first_body["items"]]


async def test_transaction_immutability_void_reverse_and_refund(
    client: AsyncClient,
) -> None:
    """Metadata edits work; money changes use void, reversal, and linked refunds."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]
    bank = await create_account(client, headers, name="Bank", account_type="asset", currency="USD")
    food = await create_category(client, headers, book_id, name="Food", category_type="expense")

    def create_payload(description: str, amount: str = "10.00") -> dict[str, Any]:
        return {
            "date": "2026-01-31",
            "description": description,
            "postings": [
                {"account_id": bank["id"], "amount": f"-{amount}"},
                {"account_id": food["id"], "amount": amount},
            ],
        }

    created = await post_transaction(client, headers, book_id, create_payload("Lunch"))
    assert created.status_code == 201, created.text
    tx_id = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/books/{book_id}/transactions/{tx_id}",
        headers=headers,
        json={"description": "Lunch with team", "payee": "Cafe", "note": "Work"},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "Lunch with team"
    assert patched.json()["payee"] == "Cafe"

    forbidden_patch = await client.patch(
        f"/api/v1/books/{book_id}/transactions/{tx_id}",
        headers=headers,
        json={"date": "2026-02-01"},
    )
    assert forbidden_patch.status_code == 422
    forbidden_kind = await post_transaction(
        client,
        headers,
        book_id,
        {
            **create_payload("Reversal kind"),
            "kind": "reversal",
        },
    )
    assert forbidden_kind.status_code == 422

    voided = await post_transaction(client, headers, book_id, create_payload("Void me"))
    void_id = voided.json()["id"]
    assert (
        await client.delete(f"/api/v1/books/{book_id}/transactions/{void_id}", headers=headers)
    ).status_code == 204
    detail = await client.get(f"/api/v1/books/{book_id}/transactions/{void_id}", headers=headers)
    assert detail.json()["voided_at"] is not None
    assert (
        await client.delete(f"/api/v1/books/{book_id}/transactions/{void_id}", headers=headers)
    ).status_code == 204

    reversed_tx = await client.post(
        f"/api/v1/books/{book_id}/transactions/{tx_id}/reverse",
        headers=headers,
        json={"date": "2026-02-01"},
    )
    assert reversed_tx.status_code == 201, reversed_tx.text
    reversal = reversed_tx.json()
    assert reversal["kind"] == "reversal"
    assert reversal["reversal_of_id"] == tx_id
    assert sum(Decimal(p["amount"]) for p in reversal["postings"]) == Decimal("0")
    again = await client.post(
        f"/api/v1/books/{book_id}/transactions/{tx_id}/reverse",
        headers=headers,
        json={"date": "2026-02-01"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ledger.already_reversed"
    void_reversed = await client.delete(
        f"/api/v1/books/{book_id}/transactions/{tx_id}", headers=headers
    )
    assert void_reversed.status_code == 409
    assert void_reversed.json()["error"]["code"] == "ledger.transaction_reversed"

    refunded = await post_transaction(
        client, headers, book_id, create_payload("Refundable", "20.00")
    )
    refund_id = refunded.json()["id"]
    refund = await client.post(
        f"/api/v1/books/{book_id}/transactions/{refund_id}/refund",
        headers=headers,
        json={
            "date": "2026-02-02",
            "postings": [
                {"account_id": food["id"], "amount": "-5.00"},
                {"account_id": bank["id"], "amount": "5.00"},
            ],
        },
    )
    assert refund.status_code == 201, refund.text
    assert refund.json()["kind"] == "refund"
    assert refund.json()["refund_of_id"] == refund_id
    other = await create_category(client, headers, book_id, name="Other", category_type="expense")
    bad_refund = await client.post(
        f"/api/v1/books/{book_id}/transactions/{refund_id}/refund",
        headers=headers,
        json={
            "date": "2026-02-02",
            "postings": [
                {"account_id": bank["id"], "amount": "5.00"},
                {"account_id": other["id"], "amount": "-5.00"},
            ],
        },
    )
    assert bad_refund.status_code == 422
    assert bad_refund.json()["error"]["code"] == "ledger.refund_invalid"


async def test_tags_and_transaction_links(client: AsyncClient) -> None:
    """Tags are unique per book and filter transaction lists."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]
    other_book = await create_book(client, headers, name="Travel", currency="USD")
    bank = await create_account(client, headers, name="Bank", account_type="asset", currency="USD")
    food = await create_category(client, headers, book_id, name="Food", category_type="expense")

    tag = await create_tag(client, headers, book_id, name="Food", color="#ff0000")
    tag_id = tag["id"]
    duplicate = await client.post(
        f"/api/v1/books/{book_id}/tags",
        headers=headers,
        json={"name": "food"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ledger.tag_exists"
    foreign_tag = await create_tag(client, headers, other_book["id"], name="Other")

    created = await post_transaction(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Tagged lunch",
            "tag_ids": [tag_id],
            "postings": [
                {"account_id": bank["id"], "amount": "-10.00"},
                {"account_id": food["id"], "amount": "10.00"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    tx_id = created.json()["id"]
    assert [item["id"] for item in created.json()["tags"]] == [tag_id]
    foreign_tag_tx = await post_transaction(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Bad tag",
            "tag_ids": [foreign_tag["id"]],
            "postings": [
                {"account_id": bank["id"], "amount": "-1.00"},
                {"account_id": food["id"], "amount": "1.00"},
            ],
        },
    )
    assert foreign_tag_tx.status_code == 404
    assert foreign_tag_tx.json()["error"]["code"] == "ledger.tag_not_found"

    filtered = await client.get(f"/api/v1/books/{book_id}/transactions?tag=food", headers=headers)
    assert [item["id"] for item in filtered.json()["items"]] == [tx_id]

    cleared = await client.patch(
        f"/api/v1/books/{book_id}/transactions/{tx_id}",
        headers=headers,
        json={"tag_ids": []},
    )
    assert cleared.status_code == 200
    assert cleared.json()["tags"] == []

    deleted = await client.delete(f"/api/v1/books/{book_id}/tags/{tag_id}", headers=headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/books/{book_id}/tags", headers=headers)).json()[
        "items"
    ] == []


async def test_shared_book_asset_privacy_and_creator_only_mutations(
    client: AsyncClient,
    app: Any,
) -> None:
    """Shared books hide private accounts and restrict transaction changes."""
    tokens = await setup_admin(client)
    owner_headers = bearer(tokens["access_token"])
    editor_headers = await create_user_tokens(client, app, "editor@example.com")
    editor = (await client.get("/api/v1/auth/me", headers=editor_headers)).json()
    book = await create_book(client, owner_headers, currency="USD")
    book_id = book["id"]
    other_book = await create_book(client, owner_headers, name="Travel", currency="USD")
    await client.post(
        f"/api/v1/books/{book_id}/members",
        headers=owner_headers,
        json={"email": "editor@example.com", "role": "editor"},
    )
    owner_bank = await create_account(
        client, owner_headers, name="Bank", account_type="asset", currency="USD"
    )
    editor_bank = await create_account(
        client, editor_headers, name="Bank", account_type="asset", currency="USD"
    )
    food = await create_category(
        client, owner_headers, book_id, name="Food", category_type="expense"
    )
    other_food = await create_category(
        client, owner_headers, other_book["id"], name="Other Food", category_type="expense"
    )

    owner_tx = await post_transaction(
        client,
        owner_headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Owner lunch",
            "postings": [
                {"account_id": owner_bank["id"], "amount": "-10.00"},
                {"account_id": food["id"], "amount": "10.00"},
            ],
        },
    )
    assert owner_tx.status_code == 201, owner_tx.text
    owner_tx_id = owner_tx.json()["id"]

    editor_view = await client.get(
        f"/api/v1/books/{book_id}/transactions/{owner_tx_id}",
        headers=editor_headers,
    )
    assert editor_view.status_code == 200
    owner_posting = next(p for p in editor_view.json()["postings"] if p["account_id"] == food["id"])
    private_posting = next(p for p in editor_view.json()["postings"] if p["account_id"] is None)
    assert owner_posting["amount"] == "10.00"
    assert private_posting["amount"] == "-10.00"
    assert (
        await client.get(f"/api/v1/accounts/{owner_bank['id']}", headers=editor_headers)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/books/{book_id}/transactions/{owner_tx_id}",
            headers=editor_headers,
            json={"description": "Hijacked"},
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/books/{book_id}/transactions/{owner_tx_id}",
            headers=editor_headers,
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/books/{book_id}/transactions/{owner_tx_id}/reverse",
            headers=editor_headers,
            json={"date": "2026-02-01"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/books/{book_id}/transactions/{owner_tx_id}/refund",
            headers=editor_headers,
            json={
                "date": "2026-02-01",
                "postings": [
                    {"account_id": owner_bank["id"], "amount": "1.00"},
                    {"account_id": food["id"], "amount": "-1.00"},
                ],
            },
        )
    ).status_code == 403

    stolen_account = await post_transaction(
        client,
        editor_headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Use owner account",
            "postings": [
                {"account_id": owner_bank["id"], "amount": "-1.00"},
                {"account_id": food["id"], "amount": "1.00"},
            ],
        },
    )
    assert stolen_account.status_code == 422
    assert stolen_account.json()["error"]["code"] == "ledger.posting_invalid"
    foreign_category = await post_transaction(
        client,
        editor_headers,
        book_id,
        {
            "date": "2026-01-31",
            "description": "Use other book category",
            "postings": [
                {"account_id": editor_bank["id"], "amount": "-1.00"},
                {"account_id": other_food["id"], "amount": "1.00"},
            ],
        },
    )
    assert foreign_category.status_code == 422
    assert foreign_category.json()["error"]["code"] == "ledger.posting_invalid"

    editor_tx = await post_transaction(
        client,
        editor_headers,
        book_id,
        {
            "date": "2026-02-01",
            "description": "Editor lunch",
            "postings": [
                {"account_id": editor_bank["id"], "amount": "-5.00"},
                {"account_id": food["id"], "amount": "5.00"},
            ],
        },
    )
    assert editor_tx.status_code == 201, editor_tx.text
    assert editor_tx.json()["created_by_user_id"] == editor["id"]
    owner_list = await client.get(f"/api/v1/books/{book_id}/transactions", headers=owner_headers)
    editor_item = next(
        item for item in owner_list.json()["items"] if item["id"] == editor_tx.json()["id"]
    )
    assert any(p["account_id"] is None for p in editor_item["postings"])
    owner_patch = await client.patch(
        f"/api/v1/books/{book_id}/transactions/{editor_tx.json()['id']}",
        headers=owner_headers,
        json={"description": "Owner edit"},
    )
    assert owner_patch.status_code == 403
    assert owner_patch.json()["error"]["code"] == "ledger.transaction_forbidden"
