from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import ConfigDict, Field, field_validator

from app.ledger.currency import CURRENCY_CODE_PATTERN, MAX_CURRENCY_CODE_LENGTH
from app.ledger.enums import AccountType
from app.ledger.schemas import LedgerModel

CurrencyCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=MAX_CURRENCY_CODE_LENGTH,
        pattern=CURRENCY_CODE_PATTERN,
    ),
]


class AccountCreate(LedgerModel):
    """New private account or book category payload."""

    id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    type: AccountType
    subtype: str | None = Field(default=None, max_length=32)
    currency: CurrencyCode | None = None
    parent_id: uuid.UUID | None = None
    icon: str | None = Field(default=None, max_length=64)
    color: str | None = Field(default=None, max_length=32)
    sort_order: int = 0


class AccountUpdate(LedgerModel):
    """Editable account metadata."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_id: uuid.UUID | None = None
    icon: str | None = Field(default=None, max_length=64)
    color: str | None = Field(default=None, max_length=32)
    sort_order: int | None = None

    @field_validator("name")
    @classmethod
    def reject_null_name(cls, value: str | None) -> str | None:
        """Reject an explicit null name while allowing an empty patch."""
        if value is None:
            raise ValueError("name cannot be null")
        return value


class AccountResponse(LedgerModel):
    """Public account and category fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    user_id: uuid.UUID | None
    book_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    name: str
    type: AccountType
    subtype: str | None
    currency: str | None
    icon: str | None
    color: str | None
    sort_order: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AccountListResponse(LedgerModel):
    """Collection of accounts or categories."""

    items: list[AccountResponse]
    next_cursor: str | None = None
