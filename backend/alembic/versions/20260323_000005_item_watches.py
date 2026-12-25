"""Add item_watches table for price drop notifications

Revision ID: 20260323_000005
Revises: 20260323_000004
Create Date: 2026-03-23 15:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260323_000005"
down_revision = "20260323_000004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "item_watches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "user_id", name="uq_item_watch"),
    )
    op.create_index("ix_item_watches_item_id", "item_watches", ["item_id"])
    op.create_index("ix_item_watches_user_id", "item_watches", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_item_watches_user_id", table_name="item_watches")
    op.drop_index("ix_item_watches_item_id", table_name="item_watches")
    op.drop_table("item_watches")
