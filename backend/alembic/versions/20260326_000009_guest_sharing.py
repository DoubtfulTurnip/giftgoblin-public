"""Guest wishlist sharing

Revision ID: 20260326_000009
Revises: 20260326_000008
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = "20260326_000009"
down_revision = "20260326_000008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "guest_wishlist_shares",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wishlist_id", sa.Integer(), sa.ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(64), unique=True, nullable=False),
        sa.Column("label", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
    )

    op.create_table(
        "guest_claims",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("share_id", sa.Integer(), sa.ForeignKey("guest_wishlist_shares.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_type", sa.String(16), nullable=False),
        sa.Column("guest_name", sa.String(100), nullable=True),
        sa.Column("guest_session_token", sa.String(64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("item_id", "guest_session_token", name="uq_guest_claims_item_session"),
    )


def downgrade():
    op.drop_table("guest_claims")
    op.drop_table("guest_wishlist_shares")
