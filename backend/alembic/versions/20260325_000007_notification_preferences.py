"""Add notification preference fields to users table.

Revision ID: 20260325_000007
Revises: 20260324_000006
Create Date: 2026-03-25 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260325_000007"
down_revision = "20260324_000006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column(
        "notify_birthday_reminders",
        sa.Boolean(),
        nullable=False,
        server_default="true"
    ))
    op.add_column("users", sa.Column(
        "notify_list_updates_digest",
        sa.Boolean(),
        nullable=False,
        server_default="true"
    ))


def downgrade() -> None:
    op.drop_column("users", "notify_list_updates_digest")
    op.drop_column("users", "notify_birthday_reminders")
