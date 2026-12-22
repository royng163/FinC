from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, ConfigDict, Field, field_validator

from app.ledger.currency import CURRENCY_CODE_PATTERN, MAX_CURRENCY_CODE_LENGTH
from app.ledger.enums import TransactionKind
from app.ledger.money import parse_decimal_string
from app.ledger.schemas import LedgerModel, MoneyString
from app.ledger.tags.schemas import TagResponse

Money = Annotated[Decimal, BeforeValidator(parse_decimal_string)]
CurrencyCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=MAX_CURRENCY_CODE_LENGTH,
        pattern=CURRENCY_CODE_PATTERN,
    ),
]


class PostingCreate(LedgerModel):
    """Signed posting input for a transaction."""

    account_id: uuid.UUID
    amount: Money
    currency: CurrencyCode | None = None
    fx_rate: Money = Decimal("1")


class TransactionCreate(LedgerModel):
    """New transaction payload with client-generated UUID support."""

    id: uuid.UUID | None = None
    date: date
    description: str = Field(min_length=1, max_length=500)
    payee: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    kind: TransactionKind = TransactionKind.STANDARD
    postings: list[PostingCreate] = Field(min_length=2, max_length=100)
    tag_ids: list[uuid.UUID] | None = None

    @field_validator("kind")
    @classmethod
    def reject_generated_kind(cls, value: TransactionKind) -> TransactionKind:
        """Allow only user-created transaction kinds through the create endpoint."""
        if value not in (TransactionKind.STANDARD, TransactionKind.TRANSFER):
            raise ValueError("kind must be standard or transfer")
        return value


class TransactionUpdate(LedgerModel):
    """Editable transaction metadata; amounts, accounts, and dates are immutable."""

    description: str | None = Field(default=None, min_length=1, max_length=500)
    payee: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    tag_ids: list[uuid.UUID] | None = None

    @field_validator("description")
    @classmethod
    def reject_null_description(cls, value: str | None) -> str | None:
        """Reject an explicit null description while allowing an empty patch."""
        if value is None:
            raise ValueError("description cannot be null")
        return value


class ReverseRequest(LedgerModel):
    """Reversal action payload."""

    date: date
    description: str | None = Field(default=None, min_length=1, max_length=500)


class RefundRequest(LedgerModel):
    """Linked partial refund payload."""

    date: date
    description: str | None = Field(default=None, min_length=1, max_length=500)
    postings: list[PostingCreate] = Field(min_length=2, max_length=100)


class PostingResponse(LedgerModel):
    """Public posting fields; private account ids are redacted for other book members."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    transaction_id: uuid.UUID
    account_id: uuid.UUID | None
    amount: MoneyString
    currency: str
    base_amount: MoneyString
    fx_rate: MoneyString
    created_at: datetime


class TransactionResponse(LedgerModel):
    """Public transaction fields with postings and tags."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    book_id: uuid.UUID
    created_by_user_id: uuid.UUID
    date: date
    description: str
    payee: str | None
    note: str | None
    kind: TransactionKind
    voided_at: datetime | None
    reversal_of_id: uuid.UUID | None
    refund_of_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    postings: list[PostingResponse]
    tags: list[TagResponse]


class TransactionListResponse(LedgerModel):
    """Cursor-paginated transaction collection."""

    items: list[TransactionResponse]
    next_cursor: str | None = None
