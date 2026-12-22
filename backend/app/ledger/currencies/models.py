from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Enum, SmallInteger, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.ledger.enums import CurrencyKind, enum_values


class Currency(Base):
    """Currency or crypto asset code with its native decimal precision."""

    __tablename__ = "currencies"
    __table_args__ = (
        CheckConstraint("decimals >= 0 AND decimals <= 18", name="ck_currencies_decimals"),
    )

    code: Mapped[str] = mapped_column(
        String(12),
        primary_key=True,
        doc="ISO 4217 fiat code or crypto asset symbol.",
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[CurrencyKind] = mapped_column(
        Enum(
            CurrencyKind,
            name="ck_currencies_kind",
            native_enum=False,
            create_constraint=True,
            length=10,
            validate_strings=True,
            values_callable=enum_values,
        ),
        nullable=False,
        doc="Fiat or crypto asset classification.",
    )
    decimals: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        doc="Native decimal places used for rounding and formatting.",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
        doc="Whether new accounts and rates may reference this currency.",
    )
