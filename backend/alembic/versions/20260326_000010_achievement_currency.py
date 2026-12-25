"""Update price-based achievement thresholds to USD equivalents.

Revision ID: 20260326_000010
Revises: 20260326_000009
Create Date: 2026-03-26
"""
from alembic import op
import sqlalchemy as sa

revision = '20260326_000010'
down_revision = '20260326_000009'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'price_usd',
            requirement_value = 600,
            description = 'Add an item worth over $600 USD (or local equivalent)'
        WHERE name = 'Dream Big'
    """)
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'price_usd_max',
            requirement_value = 6,
            description = 'Add an item worth under $6 USD (or local equivalent)'
        WHERE name = 'Bargain Hunter'
    """)
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'price_usd',
            requirement_value = 125,
            description = 'Purchase a gift worth over $125 USD (or local equivalent)'
        WHERE name = 'Big Spender'
    """)


def downgrade():
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'count',
            requirement_value = 500,
            description = 'Add an item worth over 500'
        WHERE name = 'Dream Big'
    """)
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'count',
            requirement_value = 5,
            description = 'Add an item worth under 5'
        WHERE name = 'Bargain Hunter'
    """)
    op.execute("""
        UPDATE achievements SET
            requirement_type = 'count',
            requirement_value = 100,
            description = 'Purchase a gift worth over 100'
        WHERE name = 'Big Spender'
    """)
