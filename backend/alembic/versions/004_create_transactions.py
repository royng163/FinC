"""create transactions and postings

Revision ID: 004
Revises: 003
Create Date: 2026-12-22

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create transactions and postings tables."""
    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "book_id",
            sa.Uuid(),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("payee", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False, server_default="standard"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reversal_of_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "refund_of_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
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
            "kind IN ('standard', 'transfer', 'split', 'investment', 'reversal', 'refund')",
            name="ck_transactions_kind",
        ),
    )
    op.create_index(
        "uq_transactions_reversal_of_id",
        "transactions",
        ["reversal_of_id"],
        unique=True,
        postgresql_where=sa.text("reversal_of_id IS NOT NULL"),
    )
    op.create_index(
        "ix_transactions_book_date",
        "transactions",
        ["book_id", "date", "created_at", "id"],
    )
    op.create_index(
        "ix_transactions_created_by_user_id",
        "transactions",
        ["created_by_user_id"],
    )
    op.create_table(
        "postings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "transaction_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(38, 18), nullable=False),
        sa.Column(
            "currency",
            sa.String(12),
            sa.ForeignKey("currencies.code", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("base_amount", sa.Numeric(38, 18), nullable=False),
        sa.Column("fx_rate", sa.Numeric(38, 18), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_postings_transaction_id", "postings", ["transaction_id"])
    op.create_index("ix_postings_account_id", "postings", ["account_id"])


def downgrade() -> None:
    """Drop postings and transactions tables."""
    op.drop_index("ix_postings_account_id", table_name="postings")
    op.drop_index("ix_postings_transaction_id", table_name="postings")
    op.drop_table("postings")
    op.drop_index("ix_transactions_created_by_user_id", table_name="transactions")
    op.drop_index("ix_transactions_book_date", table_name="transactions")
    op.drop_index("uq_transactions_reversal_of_id", table_name="transactions")
    op.drop_table("transactions")
