"""Record Secret Santa closing schedule and durable grouped email notices."""
from alembic import op
import sqlalchemy as sa

revision = "20261226_000054"
down_revision = "20261204_000053"
branch_labels = None
depends_on = None

def upgrade():
    for name in ("auto_end_at", "ended_at"):
        op.add_column("secret_santa_events", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.add_column("secret_santa_events", sa.Column("auto_end_timezone", sa.String(64), nullable=True))
    op.create_index("ix_secret_santa_due", "secret_santa_events", ["status", "auto_end_at"])
    op.create_table(
        "email_digest_notices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=True),
        sa.Column("audience", sa.String(16), nullable=False),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("subject", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_email_digest_user_notice"),
    )
    op.create_index("ix_email_digest_due", "email_digest_notices", ["sent_at", "due_at", "user_id"])

def downgrade():
    op.drop_index("ix_email_digest_due", table_name="email_digest_notices")
    op.drop_table("email_digest_notices")
    op.drop_index("ix_secret_santa_due", table_name="secret_santa_events")
    for name in ("auto_end_timezone", "ended_at", "auto_end_at"):
        op.drop_column("secret_santa_events", name)
