from __future__ import annotations

import uuid

from pydantic import ConfigDict, Field, field_validator

from app.ledger.schemas import LedgerModel


class TagCreate(LedgerModel):
    """New tag payload."""

    name: str = Field(min_length=1, max_length=50)
    color: str | None = Field(default=None, max_length=32)


class TagUpdate(LedgerModel):
    """Editable tag fields."""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    color: str | None = Field(default=None, max_length=32)

    @field_validator("name")
    @classmethod
    def reject_null_name(cls, value: str | None) -> str | None:
        """Reject an explicit null name while allowing an empty patch."""
        if value is None:
            raise ValueError("name cannot be null")
        return value


class TagResponse(LedgerModel):
    """Public tag fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    book_id: uuid.UUID
    name: str
    color: str | None


class TagListResponse(LedgerModel):
    """Collection of tags in a book."""

    items: list[TagResponse]
    next_cursor: str | None = None
