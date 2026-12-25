"""Feature parity: item quantity, reservations, suggestions, profile enrichment.

Revision ID: 20260326_000008
Revises: 20260325_000007
Create Date: 2026-03-26 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260326_000008"
down_revision = "20260325_000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Items: add quantity field
    op.add_column("items", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))

    # Purchases: add quantity field, drop single-item unique constraint, add per-buyer unique
    op.add_column("purchases", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))
    op.drop_constraint("purchases_item_id_key", "purchases", type_="unique")
    op.create_unique_constraint("uq_purchases_item_buyer", "purchases", ["item_id", "buyer_id"])

    # New item_reservations table
    op.create_table(
        "item_reservations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("item_id", "user_id", name="uq_item_reservation"),
    )

    # New item_suggestions table
    op.create_table(
        "item_suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wishlist_id", sa.Integer(), sa.ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("suggested_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("url", sa.String(2048), nullable=True),
        sa.Column("image_url", sa.String(2048), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(3), server_default="USD"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # Users: profile enrichment fields
    op.add_column("users", sa.Column("avatar_url", sa.String(2048), nullable=True))
    op.add_column("users", sa.Column("size_top", sa.String(10), nullable=True))
    op.add_column("users", sa.Column("size_bottom", sa.String(10), nullable=True))
    op.add_column("users", sa.Column("size_shoe", sa.String(10), nullable=True))
    op.add_column("users", sa.Column("gift_preferences", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "gift_preferences")
    op.drop_column("users", "size_shoe")
    op.drop_column("users", "size_bottom")
    op.drop_column("users", "size_top")
    op.drop_column("users", "avatar_url")
    op.drop_table("item_suggestions")
    op.drop_table("item_reservations")
    op.drop_constraint("uq_purchases_item_buyer", "purchases", type_="unique")
    op.create_unique_constraint("purchases_item_id_key", "purchases", ["item_id"])
    op.drop_column("purchases", "quantity")
    op.drop_column("items", "quantity")
