"""Bug tracking enhancements: title, resolution_note, resolved_at on bug_reports; notifications table."""
from alembic import op
import sqlalchemy as sa

revision = '20260327_000016'
down_revision = '20260326_000015'
branch_labels = None
depends_on = None


def upgrade():
    # Extend bug_reports
    op.add_column('bug_reports', sa.Column('title', sa.String(200), nullable=True))
    op.add_column('bug_reports', sa.Column('resolution_note', sa.Text, nullable=True))
    op.add_column('bug_reports', sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True))

    # New notifications table
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('body', sa.Text, nullable=True),
        sa.Column('is_read', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_notifications_user_id', 'notifications', ['user_id'])


def downgrade():
    op.drop_index('ix_notifications_user_id', 'notifications')
    op.drop_table('notifications')
    op.drop_column('bug_reports', 'resolved_at')
    op.drop_column('bug_reports', 'resolution_note')
    op.drop_column('bug_reports', 'title')
