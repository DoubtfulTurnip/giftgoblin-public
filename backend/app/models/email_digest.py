"""Durable queue for non-urgent user notices, not transaction/security mail."""
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from app.core.database import Base


class EmailDigestNotice(Base):
    __tablename__ = "email_digest_notices"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=True)
    audience = Column(String(16), nullable=False)
    dedupe_key = Column(String(64), nullable=False)
    subject = Column(String(300), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    due_at = Column(DateTime(timezone=True), nullable=False)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_email_digest_user_notice"),
        Index("ix_email_digest_due", "sent_at", "due_at", "user_id"),
    )
