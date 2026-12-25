"""Reservation expiry, and who bought an item

Revision ID: 20261120_000044
Revises: 20261119_000043
Create Date: 2026-11-20
"""
from alembic import op
import sqlalchemy as sa

revision = '20261120_000044'
down_revision = '20261119_000043'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('items', sa.Column('bought_by_user_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_items_bought_by_user_id_users', 'items', 'users',
        ['bought_by_user_id'], ['id'], ondelete='SET NULL',
    )

    op.add_column('item_reservations', sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('item_reservations', sa.Column('expiry_warning_sent_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('guest_claims', sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True))

    # Everyone who already has a reservation gets a fresh 7 days rather than being cut off on deploy.
    op.execute("UPDATE item_reservations SET expires_at = now() + interval '7 days'")
    op.execute("UPDATE guest_claims SET expires_at = now() + interval '7 days' WHERE claim_type = 'reserve'")


def downgrade() -> None:
    op.drop_column('guest_claims', 'expires_at')
    op.drop_column('item_reservations', 'expiry_warning_sent_at')
    op.drop_column('item_reservations', 'expires_at')
    op.drop_constraint('fk_items_bought_by_user_id_users', 'items', type_='foreignkey')
    op.drop_column('items', 'bought_by_user_id')
