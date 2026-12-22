from __future__ import annotations

import uuid

from pydantic import ConfigDict

from app.ledger.schemas import LedgerModel, MoneyString


class AccountBalanceResponse(LedgerModel):
    """Current native and user-base balance for one private account."""

    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    currency: str | None
    amount: MoneyString | None
    base_amount: MoneyString
    base_currency: str


class NetWorthResponse(LedgerModel):
    """User net worth in the user's base currency."""

    model_config = ConfigDict(extra="forbid")

    amount: MoneyString
    currency: str


class CategoryBalanceResponse(LedgerModel):
    """Book-base balance for one income or expense category."""

    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID
    book_id: uuid.UUID
    amount: MoneyString | None
    base_amount: MoneyString
    base_currency: str


class CategoryBalanceListResponse(LedgerModel):
    """Collection of category balances in a book."""

    items: list[CategoryBalanceResponse]
    next_cursor: str | None = None
