from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, ConfigDict, Field

from app.ledger.currency import CURRENCY_CODE_PATTERN, MAX_CURRENCY_CODE_LENGTH
from app.ledger.money import parse_decimal_string
from app.ledger.schemas import LedgerModel, MoneyString

Money = Annotated[Decimal, BeforeValidator(parse_decimal_string)]
CurrencyCode = Annotated[
    str,
    Field(
        min_length=3,
        max_length=MAX_CURRENCY_CODE_LENGTH,
        pattern=CURRENCY_CODE_PATTERN,
    ),
]


class FxRateCreate(LedgerModel):
    """Manual exchange rate payload."""

    date: date
    base_currency: CurrencyCode
    quote_currency: CurrencyCode
    rate: Money
    source: str = Field(default="manual", min_length=1, max_length=100)


class FxRateResponse(LedgerModel):
    """Public exchange rate fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    date: date
    base_currency: str
    quote_currency: str
    rate: MoneyString
    source: str
    is_manual: bool
    fetched_at: datetime | None


class FxRateListResponse(LedgerModel):
    """Collection of exchange rates."""

    items: list[FxRateResponse]
    next_cursor: str | None = None
