from sqlalchemy import Column, Integer, ForeignKey, DateTime, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class BugVote(Base):
    """A user's upvote on a bug report or feature request."""
    __tablename__ = "bug_votes"

    id = Column(Integer, primary_key=True, index=True)
    bug_report_id = Column(Integer, ForeignKey("bug_reports.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("bug_report_id", "user_id", name="uq_bug_votes_report_user"),)

    bug_report = relationship("BugReport", back_populates="votes")
    user = relationship("User")
