"""Support voucher item type: allow multiple purchases per buyer

Revision ID: 20260713_000031
Revises: 20260617_000030
Create Date: 2026-07-13
"""
from alembic import op

revision = '20260713_000031'
down_revision = '20260617_000030'
branch_labels = None
depends_on = None


def upgrade():
    # Voucher items can be purchased more than once by the same buyer
    # (e.g. buying several gift cards over time). Uniqueness for regular
    # items is now enforced at the application layer instead.
    op.drop_constraint('uq_purchases_item_buyer', 'purchases', type_='unique')


def downgrade():
    op.create_unique_constraint('uq_purchases_item_buyer', 'purchases', ['item_id', 'buyer_id'])
