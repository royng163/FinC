"""create tags and transaction tags

Revision ID: 005
Revises: 004
Create Date: 2026-12-22

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create tags and transaction_tags tables."""
    op.create_table(
        "tags",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "book_id",
            sa.Uuid(),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("color", sa.String(32), nullable=True),
    )
    op.execute("CREATE UNIQUE INDEX uq_tags_book_name ON tags (book_id, lower(name))")
    op.create_table(
        "transaction_tags",
        sa.Column(
            "transaction_id",
            sa.Uuid(),
            sa.ForeignKey("transactions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            sa.Uuid(),
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_transaction_tags_tag_id", "transaction_tags", ["tag_id"])


def downgrade() -> None:
    """Drop transaction_tags and tags tables."""
    op.drop_index("ix_transaction_tags_tag_id", table_name="transaction_tags")
    op.drop_table("transaction_tags")
    op.execute("DROP INDEX uq_tags_book_name")
    op.drop_table("tags")
