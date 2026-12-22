from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.ledger_support import (
    bearer,
    create_account,
    create_book,
    create_category,
    post_transaction,
    setup_admin,
)

pytestmark = pytest.mark.integration


async def _post(
    client: AsyncClient,
    headers: dict[str, str],
    book_id: str,
    payload: dict[str, Any],
) -> Any:
    """Post a transaction and assert that the request succeeded."""
    response = await post_transaction(client, headers, book_id, payload)
    assert response.status_code == 201, response.text
    return response


async def test_balances_net_worth_and_category_totals(client: AsyncClient) -> None:
    """Balances use non-voided postings and net worth includes assets and liabilities."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]
    bank = await create_account(client, headers, name="Bank", account_type="asset", currency="USD")
    card = await create_account(
        client, headers, name="Card", account_type="liability", currency="USD"
    )
    food = await create_category(client, headers, book_id, name="Food", category_type="expense")
    salary = await create_category(client, headers, book_id, name="Salary", category_type="income")

    salary_tx = await _post(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-01",
            "description": "Salary",
            "postings": [
                {"account_id": bank["id"], "amount": "1000.00"},
                {"account_id": salary["id"], "amount": "-1000.00"},
            ],
        },
    )
    assert salary_tx.status_code == 201
    expense = await _post(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-02",
            "description": "Groceries",
            "postings": [
                {"account_id": bank["id"], "amount": "-10.00"},
                {"account_id": food["id"], "amount": "10.00"},
            ],
        },
    )
    card_spend = await _post(
        client,
        headers,
        book_id,
        {
            "date": "2026-01-03",
            "description": "Card dinner",
            "postings": [
                {"account_id": card["id"], "amount": "-100.00"},
                {"account_id": food["id"], "amount": "100.00"},
            ],
        },
    )

    bank_balance = await client.get(f"/api/v1/accounts/{bank['id']}/balance", headers=headers)
    assert bank_balance.status_code == 200
    assert bank_balance.json()["currency"] == "USD"
    assert Decimal(bank_balance.json()["amount"]) == Decimal("990.00")
    assert Decimal(bank_balance.json()["base_amount"]) == Decimal("990.00")
    assert bank_balance.json()["base_currency"] == "USD"

    card_balance = await client.get(f"/api/v1/accounts/{card['id']}/balance", headers=headers)
    assert Decimal(card_balance.json()["amount"]) == Decimal("-100.00")

    food_balance = await client.get(
        f"/api/v1/books/{book_id}/categories/{food['id']}/balance", headers=headers
    )
    assert food_balance.status_code == 200
    assert food_balance.json()["amount"] is None
    assert Decimal(food_balance.json()["base_amount"]) == Decimal("110.00")
    category_list = await client.get(
        f"/api/v1/books/{book_id}/categories/balances", headers=headers
    )
    category_amounts = {
        item["category_id"]: Decimal(item["base_amount"]) for item in category_list.json()["items"]
    }
    assert category_amounts[food["id"]] == Decimal("110.00")
    assert category_amounts[salary["id"]] == Decimal("-1000.00")

    worth = await client.get("/api/v1/net-worth", headers=headers)
    assert worth.status_code == 200
    assert Decimal(worth.json()["amount"]) == Decimal("890.00")
    assert worth.json()["currency"] == "USD"

    voided = await client.delete(
        f"/api/v1/books/{book_id}/transactions/{expense.json()['id']}", headers=headers
    )
    assert voided.status_code == 204
    worth_after_void = await client.get("/api/v1/net-worth", headers=headers)
    assert Decimal(worth_after_void.json()["amount"]) == Decimal("900.00")
    food_after_void = await client.get(
        f"/api/v1/books/{book_id}/categories/{food['id']}/balance", headers=headers
    )
    assert Decimal(food_after_void.json()["base_amount"]) == Decimal("100.00")

    reversal = await client.post(
        f"/api/v1/books/{book_id}/transactions/{card_spend.json()['id']}/reverse",
        headers=headers,
        json={"date": "2026-01-04"},
    )
    assert reversal.status_code == 201, reversal.text
    worth_after_reversal = await client.get("/api/v1/net-worth", headers=headers)
    assert Decimal(worth_after_reversal.json()["amount"]) == Decimal("1000.00")
    food_after_reversal = await client.get(
        f"/api/v1/books/{book_id}/categories/{food['id']}/balance", headers=headers
    )
    assert Decimal(food_after_reversal.json()["base_amount"]) == Decimal("0.00")


async def test_manual_fx_rate_and_crypto_net_worth(client: AsyncClient) -> None:
    """Manual FX rates convert crypto balances to the user's base currency."""
    tokens = await setup_admin(client)
    headers = bearer(tokens["access_token"])
    book = await create_book(client, headers, currency="USD")
    book_id = book["id"]
    btc = await create_account(
        client, headers, name="Bitcoin", account_type="asset", currency="BTC"
    )
    food = await create_category(client, headers, book_id, name="Food", category_type="expense")
    today = datetime.now(UTC).date().isoformat()

    rate = await client.post(
        "/api/v1/fx-rates",
        headers=headers,
        json={
            "date": today,
            "base_currency": "BTC",
            "quote_currency": "USD",
            "rate": "100000",
        },
    )
    assert rate.status_code == 201, rate.text
    assert rate.json()["is_manual"] is True
    duplicate = await client.post(
        "/api/v1/fx-rates",
        headers=headers,
        json={
            "date": today,
            "base_currency": "BTC",
            "quote_currency": "USD",
            "rate": "100000",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "fx.rate_exists"
    invalid = await client.post(
        "/api/v1/fx-rates",
        headers=headers,
        json={
            "date": today,
            "base_currency": "USD",
            "quote_currency": "USD",
            "rate": "2",
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "fx.rate_invalid"

    created = await _post(
        client,
        headers,
        book_id,
        {
            "date": "2026-02-01",
            "description": "Receive bitcoin",
            "postings": [
                {"account_id": btc["id"], "amount": "1.00000000", "fx_rate": "100000"},
                {
                    "account_id": food["id"],
                    "amount": "-1.00000000",
                    "currency": "BTC",
                    "fx_rate": "100000",
                },
            ],
        },
    )
    assert created.status_code == 201

    balance = await client.get(f"/api/v1/accounts/{btc['id']}/balance", headers=headers)
    assert balance.status_code == 200
    assert balance.json()["currency"] == "BTC"
    assert Decimal(balance.json()["amount"]) == Decimal("1.00000000")
    assert Decimal(balance.json()["base_amount"]) == Decimal("100000.00")
    worth = await client.get("/api/v1/net-worth", headers=headers)
    assert Decimal(worth.json()["amount"]) == Decimal("100000.00")
    rates = await client.get("/api/v1/fx-rates?base=BTC&quote=USD", headers=headers)
    assert len(rates.json()["items"]) == 1
