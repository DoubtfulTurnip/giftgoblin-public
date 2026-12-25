"""Add user location fields: timezone, country_code, preferred_currency

Revision ID: 20260324_000006
Revises: 20260323_000005
Create Date: 2026-03-24 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260324_000006"
down_revision = "20260323_000005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("timezone", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("country_code", sa.String(2), nullable=True))
    op.add_column("users", sa.Column("preferred_currency", sa.String(3), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "preferred_currency")
    op.drop_column("users", "country_code")
    op.drop_column("users", "timezone")
