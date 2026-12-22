from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

MoneyString = Annotated[
    Decimal,
    PlainSerializer(lambda value: format(value, "f"), return_type=str, when_used="json"),
]


class LedgerModel(BaseModel):
    """Base schema that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")
