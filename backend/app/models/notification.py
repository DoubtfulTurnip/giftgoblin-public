from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, event
from sqlalchemy.orm import Session, relationship
from sqlalchemy.sql import func
from app.core.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=True)
    link = Column(String(500), nullable=True)
    is_read = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())



@event.listens_for(Session, "after_flush")
def _collect_new_notifications(session, flush_context):
    pending = session.info.setdefault("pending_push", [])
    for obj in session.new:
        if isinstance(obj, Notification):
            pending.append((obj.user_id, obj.title, obj.body or "", *((obj.link,) if obj.link else ())))


@event.listens_for(Session, "after_commit")
def _push_committed_notifications(session):
    pending = session.info.pop("pending_push", None)
    if pending:
        from app.core.push import deliver_async

        deliver_async(pending)


@event.listens_for(Session, "after_rollback")
def _forget_rolled_back_notifications(session):
    session.info.pop("pending_push", None)
