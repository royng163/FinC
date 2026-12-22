from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FxRate(Base):
    """Historical exchange rate for a currency pair and source."""

    __tablename__ = "fx_rates"
    __table_args__ = (
        CheckConstraint("rate > 0", name="ck_fx_rates_rate"),
        Index(
            "uq_fx_rates_date_pair_source",
            "date",
            "base_currency",
            "quote_currency",
            "source",
            unique=True,
        ),
        Index("ix_fx_rates_pair_date", "base_currency", "quote_currency", "date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    base_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code", ondelete="RESTRICT"),
        nullable=False,
        doc="Currency being converted from.",
    )
    quote_currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code", ondelete="RESTRICT"),
        nullable=False,
        doc="Currency being converted to.",
    )
    rate: Mapped[Decimal] = mapped_column(
        Numeric(38, 18),
        nullable=False,
        doc="Quote-currency amount per one base-currency unit.",
    )
    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        doc="Provider or manual entry that supplied the rate.",
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        doc="Manual rates take precedence over provider rates for lookup.",
    )
    fetched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Time the provider or user supplied the rate; null when unknown.",
    )
