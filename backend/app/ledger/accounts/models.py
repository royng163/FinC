from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.ledger.enums import AccountType, enum_values


class Account(Base):
    """User-owned balance account or book-owned income/expense category."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "(type IN ('asset', 'liability', 'equity') AND user_id IS NOT NULL "
            "AND book_id IS NULL AND currency IS NOT NULL) "
            "OR (type IN ('income', 'expense') AND book_id IS NOT NULL "
            "AND user_id IS NULL AND currency IS NULL)",
            name="ck_accounts_scope",
        ),
        Index(
            "uq_accounts_user_parent_name",
            "user_id",
            "parent_id",
            "name",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "uq_accounts_book_parent_name",
            "book_id",
            "parent_id",
            "name",
            unique=True,
            postgresql_where=text("book_id IS NOT NULL"),
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_accounts_user_id", "user_id"),
        Index("ix_accounts_book_id", "book_id"),
        Index("ix_accounts_parent_id", "parent_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        doc="Owner of a private balance account; null for book categories.",
    )
    book_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"),
        nullable=True,
        doc="Book that owns an income or expense category; null for private accounts.",
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=True,
        doc="Optional same-scope account or category parent.",
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[AccountType] = mapped_column(
        Enum(
            AccountType,
            name="ck_accounts_type",
            native_enum=False,
            create_constraint=True,
            length=16,
            validate_strings=True,
            values_callable=enum_values,
        ),
        nullable=False,
        doc="Balance account type or income/expense category type.",
    )
    subtype: Mapped[str | None] = mapped_column(String(32), nullable=True)
    currency: Mapped[str | None] = mapped_column(
        ForeignKey("currencies.code", ondelete="RESTRICT"),
        nullable=True,
        doc="Native currency of a balance account; null for income and expense categories.",
    )
    icon: Mapped[str | None] = mapped_column(String(64), nullable=True)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Set when the account is archived; postings remain for history.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
