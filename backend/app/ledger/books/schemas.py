from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import ConfigDict, EmailStr, Field, field_validator

from app.ledger.currency import CURRENCY_CODE_PATTERN, MAX_CURRENCY_CODE_LENGTH
from app.ledger.enums import BookRole
from app.ledger.schemas import LedgerModel

CurrencyCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=MAX_CURRENCY_CODE_LENGTH,
        pattern=CURRENCY_CODE_PATTERN,
    ),
]


class BookCreate(LedgerModel):
    """New book payload; the client may choose the UUID."""

    id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    base_currency: CurrencyCode | None = None


class BookUpdate(LedgerModel):
    """Editable book fields."""

    name: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def reject_null_name(cls, value: str | None) -> str | None:
        """Reject an explicit null name while allowing an empty patch."""
        if value is None:
            raise ValueError("name cannot be null")
        return value


class BookResponse(LedgerModel):
    """Public book fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    base_currency: str
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BookListResponse(LedgerModel):
    """Collection of books the caller can access."""

    items: list[BookResponse]
    next_cursor: str | None = None


class BookMemberAdd(LedgerModel):
    """Invite an existing user to a book."""

    email: EmailStr
    role: BookRole = BookRole.EDITOR


class BookMemberUpdate(LedgerModel):
    """Change a book member's role."""

    role: BookRole


class BookMemberResponse(LedgerModel):
    """Public book membership fields."""

    book_id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    role: BookRole
    created_at: datetime


class BookMemberListResponse(LedgerModel):
    """Collection of members in a book."""

    items: list[BookMemberResponse]
    next_cursor: str | None = None
