"""create currencies, books, book members, and accounts

Revision ID: 003
Revises: 002
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.ledger.currencies.catalog import CURRENCIES

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create currency, book, membership, and account tables."""
    currencies = op.create_table(
        "currencies",
        sa.Column("code", sa.String(12), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("decimals", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("kind IN ('fiat', 'crypto')", name="ck_currencies_kind"),
        sa.CheckConstraint("decimals >= 0 AND decimals <= 18", name="ck_currencies_decimals"),
    )
    op.bulk_insert(
        currencies,
        [
            {
                "code": currency.code,
                "name": currency.name,
                "kind": currency.kind.value,
                "decimals": currency.decimals,
                "is_active": True,
            }
            for currency in CURRENCIES
        ],
    )

    op.add_column(
        "users",
        sa.Column("base_currency", sa.String(12), nullable=False, server_default="USD"),
    )
    op.create_foreign_key(
        "fk_users_base_currency",
        "users",
        "currencies",
        ["base_currency"],
        ["code"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "books",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column(
            "base_currency",
            sa.String(12),
            sa.ForeignKey("currencies.code", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_books_owner_id", "books", ["owner_id"])

    op.create_table(
        "book_members",
        sa.Column(
            "book_id",
            sa.Uuid(),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="ck_book_members_role"),
    )
    op.create_index("ix_book_members_user_id", "book_members", ["user_id"])

    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "book_id",
            sa.Uuid(),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "parent_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("subtype", sa.String(32), nullable=True),
        sa.Column(
            "currency",
            sa.String(12),
            sa.ForeignKey("currencies.code", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("icon", sa.String(64), nullable=True),
        sa.Column("color", sa.String(32), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "type IN ('asset', 'liability', 'income', 'expense', 'equity')",
            name="ck_accounts_type",
        ),
        sa.CheckConstraint(
            "(type IN ('asset', 'liability', 'equity') AND user_id IS NOT NULL "
            "AND book_id IS NULL AND currency IS NOT NULL) "
            "OR (type IN ('income', 'expense') AND book_id IS NOT NULL "
            "AND user_id IS NULL AND currency IS NULL)",
            name="ck_accounts_scope",
        ),
    )
    op.create_index(
        "uq_accounts_user_parent_name",
        "accounts",
        ["user_id", "parent_id", "name"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
        postgresql_nulls_not_distinct=True,
    )
    op.create_index(
        "uq_accounts_book_parent_name",
        "accounts",
        ["book_id", "parent_id", "name"],
        unique=True,
        postgresql_where=sa.text("book_id IS NOT NULL"),
        postgresql_nulls_not_distinct=True,
    )
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])
    op.create_index("ix_accounts_book_id", "accounts", ["book_id"])
    op.create_index("ix_accounts_parent_id", "accounts", ["parent_id"])


def downgrade() -> None:
    """Drop account, membership, book, and currency additions."""
    op.drop_index("ix_accounts_parent_id", table_name="accounts")
    op.drop_index("ix_accounts_book_id", table_name="accounts")
    op.drop_index("ix_accounts_user_id", table_name="accounts")
    op.drop_index("uq_accounts_book_parent_name", table_name="accounts")
    op.drop_index("uq_accounts_user_parent_name", table_name="accounts")
    op.drop_table("accounts")
    op.drop_index("ix_book_members_user_id", table_name="book_members")
    op.drop_table("book_members")
    op.drop_index("ix_books_owner_id", table_name="books")
    op.drop_table("books")
    op.drop_constraint("fk_users_base_currency", "users", type_="foreignkey")
    op.drop_column("users", "base_currency")
    op.drop_table("currencies")
