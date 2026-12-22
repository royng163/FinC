"""create fx rates

Revision ID: 006
Revises: 005
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the fx_rates table and its indexes."""
    op.create_table(
        "fx_rates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "base_currency",
            sa.String(12),
            sa.ForeignKey("currencies.code", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "quote_currency",
            sa.String(12),
            sa.ForeignKey("currencies.code", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("rate", sa.Numeric(38, 18), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("rate > 0", name="ck_fx_rates_rate"),
    )
    op.create_index(
        "uq_fx_rates_date_pair_source",
        "fx_rates",
        ["date", "base_currency", "quote_currency", "source"],
        unique=True,
    )
    op.create_index(
        "ix_fx_rates_pair_date",
        "fx_rates",
        ["base_currency", "quote_currency", "date"],
    )


def downgrade() -> None:
    """Drop the fx_rates table and its indexes."""
    op.drop_index("ix_fx_rates_pair_date", table_name="fx_rates")
    op.drop_index("uq_fx_rates_date_pair_source", table_name="fx_rates")
    op.drop_table("fx_rates")
