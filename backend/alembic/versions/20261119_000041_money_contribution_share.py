"""Record which guest link a money contribution came through

Revision ID: 20261119_000041
Revises: 20261118_000040
Create Date: 2026-11-19
"""
from alembic import op
import sqlalchemy as sa

revision = '20261119_000041'
down_revision = '20261118_000040'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('money_contributions', sa.Column('share_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_money_contributions_share_id', 'money_contributions', 'guest_wishlist_shares',
        ['share_id'], ['id'], ondelete='SET NULL',
    )
    # Old guest contributions: attribute them when the list has exactly one guest link.
    op.execute(sa.text("""
        UPDATE money_contributions SET share_id = (
            SELECT MIN(s.id) FROM guest_wishlist_shares s
            JOIN items i ON i.wishlist_id = s.wishlist_id
            WHERE i.id = money_contributions.item_id
        )
        WHERE guest_session_token IS NOT NULL AND share_id IS NULL AND (
            SELECT COUNT(*) FROM guest_wishlist_shares s
            JOIN items i ON i.wishlist_id = s.wishlist_id
            WHERE i.id = money_contributions.item_id
        ) = 1
    """))


def downgrade() -> None:
    op.drop_constraint('fk_money_contributions_share_id', 'money_contributions', type_='foreignkey')
    op.drop_column('money_contributions', 'share_id')
