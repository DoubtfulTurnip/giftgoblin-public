"""share invites

Revision ID: 20260320_000002
Revises: 20260320_000001
Create Date: 2026-03-20 14:45:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_000002"
down_revision = "20260320_000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "share_invites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("wishlist_id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("can_edit", sa.Boolean(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("accepted_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["wishlist_id"], ["wishlists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_share_invites_id"), "share_invites", ["id"], unique=False)
    op.create_index(op.f("ix_share_invites_token"), "share_invites", ["token"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_share_invites_token"), table_name="share_invites")
    op.drop_index(op.f("ix_share_invites_id"), table_name="share_invites")
    op.drop_table("share_invites")
