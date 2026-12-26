from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, UniqueConstraint, Boolean, Text, Index, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class Group(Base):
    __tablename__ = "groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    description = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    members = relationship("GroupMember", back_populates="group", cascade="all, delete-orphan")
    creator = relationship("User", foreign_keys=[created_by])


class GroupMember(Base):
    __tablename__ = "group_members"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    joined_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("Group", back_populates="members")
    user = relationship("User")

    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_group_member"),)


class GroupInvite(Base):
    """Pending invitation from a group owner to a user."""
    __tablename__ = "group_invites"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False)
    invited_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    invited_by_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(16), nullable=False, default="pending")  # pending | accepted | declined
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    responded_at = Column(DateTime(timezone=True), nullable=True)

    group = relationship("Group")
    invited_user = relationship("User", foreign_keys=[invited_user_id])
    invited_by = relationship("User", foreign_keys=[invited_by_id])

    __table_args__ = (
        UniqueConstraint("group_id", "invited_user_id", name="uq_group_invite_pending"),
    )


class SecretSantaEvent(Base):
    __tablename__ = "secret_santa_events"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False, default="Secret Santa")
    budget = Column(Float, nullable=True)
    currency = Column(String(3), nullable=True, default="USD")
    draw_date = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(16), nullable=False, default="pending")  # pending | drawn | complete | ended
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    join_token = Column(String(32), unique=True, nullable=True, index=True)
    join_enabled = Column(Boolean, nullable=False, default=True, server_default="true")
    exchange_date = Column(DateTime(timezone=True), nullable=True)
    description = Column(Text, nullable=True)
    gift_reminder_sent_at = Column(DateTime(timezone=True), nullable=True)
    auto_end_at = Column(DateTime(timezone=True), nullable=True)
    auto_end_timezone = Column(String(64), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    group = relationship("Group")
    creator = relationship("User", foreign_keys=[created_by])
    assignments = relationship("SecretSantaAssignment", back_populates="event", cascade="all, delete-orphan")
    exclusions = relationship("SecretSantaExclusion", back_populates="event", cascade="all, delete-orphan")
    participants = relationship("SecretSantaParticipant", back_populates="event", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_secret_santa_due", "status", "auto_end_at"),)


class SecretSantaParticipant(Base):
    __tablename__ = "secret_santa_participants"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("secret_santa_events.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source = Column(String(16), nullable=False, default="guest")  # member | guest | organiser
    display_name = Column(String(100), nullable=False)
    name_key = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    email_nudges = Column(Boolean, nullable=False, default=True, server_default="true")
    token_hash = Column(String(64), unique=True, nullable=True, index=True)
    pin_hash = Column(String(255), nullable=True)
    pin_failed = Column(Integer, nullable=False, default=0, server_default="0")
    pin_locked_until = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(16), nullable=False, default="in")  # in | opted_out | removed
    about_likes = Column(Text, nullable=True)
    about_dislikes = Column(Text, nullable=True)
    about_notes = Column(Text, nullable=True)
    about_notified_at = Column(DateTime(timezone=True), nullable=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="SET NULL"), nullable=True)
    joined_at = Column(DateTime(timezone=True), server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    revealed_at = Column(DateTime(timezone=True), nullable=True)
    link_saved_at = Column(DateTime(timezone=True), nullable=True)

    event = relationship("SecretSantaEvent", back_populates="participants")
    user = relationship("User")
    shared_wishlists = relationship(
        "SecretSantaParticipantWishlist",
        cascade="all, delete-orphan",
        order_by="SecretSantaParticipantWishlist.id",
    )

    @property
    def wishlist_ids(self) -> list[int]:
        return [w.wishlist_id for w in self.shared_wishlists]

    __table_args__ = (
        UniqueConstraint("event_id", "name_key", name="uq_ss_participant_name"),
        Index(
            "uq_ss_participant_event_user",
            "event_id",
            "user_id",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
            sqlite_where=text("user_id IS NOT NULL"),
        ),
    )


class SecretSantaAssignment(Base):
    __tablename__ = "secret_santa_assignments"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("secret_santa_events.id", ondelete="CASCADE"), nullable=False)
    giver_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    receiver_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    giver_participant_id = Column(Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=True)
    receiver_participant_id = Column(Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=True)
    purchased = Column(Boolean, nullable=False, default=False, server_default="false")
    purchased_at = Column(DateTime(timezone=True), nullable=True)

    event = relationship("SecretSantaEvent", back_populates="assignments")
    giver = relationship("User", foreign_keys=[giver_id])
    receiver = relationship("User", foreign_keys=[receiver_id])
    giver_participant = relationship("SecretSantaParticipant", foreign_keys=[giver_participant_id])
    receiver_participant = relationship("SecretSantaParticipant", foreign_keys=[receiver_participant_id])

    __table_args__ = (
        UniqueConstraint("event_id", "giver_id", name="uq_ss_assignment_giver"),
        UniqueConstraint("event_id", "giver_participant_id", name="uq_ss_assignment_giver_participant"),
    )


class SecretSantaOptOut(Base):
    __tablename__ = "secret_santa_opt_outs"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("secret_santa_events.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    event = relationship("SecretSantaEvent")
    user = relationship("User")

    __table_args__ = (UniqueConstraint("event_id", "user_id", name="uq_ss_opt_out"),)


class SecretSantaExclusion(Base):
    __tablename__ = "secret_santa_exclusions"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("secret_santa_events.id", ondelete="CASCADE"), nullable=False)
    user_a_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    user_b_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    participant_a_id = Column(Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=True)
    participant_b_id = Column(Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=True)

    event = relationship("SecretSantaEvent", back_populates="exclusions")
    user_a = relationship("User", foreign_keys=[user_a_id])
    user_b = relationship("User", foreign_keys=[user_b_id])
    participant_a = relationship("SecretSantaParticipant", foreign_keys=[participant_a_id])
    participant_b = relationship("SecretSantaParticipant", foreign_keys=[participant_b_id])


class SecretSantaParticipantWishlist(Base):
    __tablename__ = "secret_santa_participant_wishlists"

    id = Column(Integer, primary_key=True, index=True)
    participant_id = Column(
        Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False, index=True)

    wishlist = relationship("WishList")

    __table_args__ = (UniqueConstraint("participant_id", "wishlist_id", name="uq_ss_participant_wishlist"),)
