from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.ledger.enums import TransactionKind, enum_values


class Transaction(Base):
    """One book transaction with one or more balanced postings."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index(
            "uq_transactions_reversal_of_id",
            "reversal_of_id",
            unique=True,
            postgresql_where=text("reversal_of_id IS NOT NULL"),
        ),
        Index("ix_transactions_book_date", "book_id", "date", "created_at", "id"),
        Index("ix_transactions_created_by_user_id", "created_by_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    book_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"),
        nullable=False,
        doc="Book that owns the transaction.",
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        doc="User who created the transaction; only this user may mutate it.",
    )
    date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        doc="Local calendar date of the transaction.",
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    payee: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        doc="Optional merchant or counterparty name for search and reports.",
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[TransactionKind] = mapped_column(
        Enum(
            TransactionKind,
            name="ck_transactions_kind",
            native_enum=False,
            create_constraint=True,
            length=16,
            validate_strings=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=TransactionKind.STANDARD,
        doc="Transaction kind; reversal and refund rows are created by actions.",
    )
    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Set when voided; postings remain but are excluded from balances.",
    )
    reversal_of_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="RESTRICT"),
        nullable=True,
        doc="Original transaction reversed by this row; one reversal per original.",
    )
    refund_of_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="RESTRICT"),
        nullable=True,
        doc="Original transaction partially refunded by this row; multiple refunds allowed.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Posting(Base):
    """Signed debit-positive line of a transaction in a posting currency."""

    __tablename__ = "postings"
    __table_args__ = (
        Index("ix_postings_transaction_id", "transaction_id"),
        Index("ix_postings_account_id", "account_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("transactions.id", ondelete="RESTRICT"),
        nullable=False,
        doc="Transaction that owns this posting.",
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        doc="Account or category receiving the signed posting.",
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(38, 18),
        nullable=False,
        doc="Signed amount in the posting currency; debit is positive.",
    )
    currency: Mapped[str] = mapped_column(
        ForeignKey("currencies.code", ondelete="RESTRICT"),
        nullable=False,
        doc="Currency of the posting amount.",
    )
    base_amount: Mapped[Decimal] = mapped_column(
        Numeric(38, 18),
        nullable=False,
        doc="Signed amount in the book base currency at the transaction date.",
    )
    fx_rate: Mapped[Decimal] = mapped_column(
        Numeric(38, 18),
        nullable=False,
        default=Decimal("1"),
        server_default="1",
        doc="Book base-currency amount per one posting-currency unit.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
