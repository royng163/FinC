from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LedgerModel(BaseModel):
    """Base schema that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")
