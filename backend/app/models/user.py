from sqlalchemy import Boolean, Column, Integer, String, DateTime, Date, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=True)  # Nullable for OAuth-only users
    full_name = Column(String, nullable=True)
    birthday = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)

    # MFA
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String, nullable=True)

    # OAuth
    oauth_provider = Column(String, nullable=True)
    oauth_subject = Column(String, nullable=True)

    # Location / Localisation
    timezone = Column(String(64), nullable=True)        # IANA timezone e.g. "Pacific/Auckland"
    country_code = Column(String(2), nullable=True)     # ISO 3166-1 alpha-2 e.g. "NZ"
    preferred_currency = Column(String(3), nullable=True)  # ISO 4217 e.g. "NZD"

    # Notification preferences
    notify_birthday_reminders = Column(Boolean, nullable=False, default=True, server_default="true")
    notify_list_updates_digest = Column(Boolean, nullable=False, default=True, server_default="true")
    notify_group_added = Column(Boolean, nullable=False, default=True, server_default="true")
    notify_reservation_reminders = Column(Boolean, nullable=False, default=True, server_default="true")  # email: reservation ending
    notify_reservation_push = Column(Boolean, nullable=False, default=True, server_default="true")  # push and in-app: reservation ending

    # Privacy
    profile_visible  = Column(Boolean, nullable=False, default=True, server_default="true")

    # UI preference
    preferred_theme  = Column(String(10), nullable=True)    # 'light' | 'dark' | None

    # Profile enrichment
    avatar_url       = Column(String(2048), nullable=True)
    size_top         = Column(String(10), nullable=True)    # e.g. "M", "L", "XL"
    size_bottom      = Column(String(10), nullable=True)    # e.g. "32x32"
    size_shoe        = Column(String(10), nullable=True)    # e.g. "10", "EU 44"
    gift_preferences = Column(Text, nullable=True)          # free text: hobbies, interests

    # Timestamps
    tour_pending = Column(Boolean, nullable=False, default=False, server_default="false")
    tour_completed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_login = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    lists = relationship("WishList", back_populates="owner", cascade="all, delete-orphan")
    items = relationship("Item", back_populates="owner", cascade="all, delete-orphan", foreign_keys="Item.owner_id")
    purchases = relationship("Purchase", back_populates="buyer", cascade="all, delete-orphan")
    achievements = relationship("UserAchievement", back_populates="user", cascade="all, delete-orphan")
    shared_lists = relationship("SharedList", back_populates="user", cascade="all, delete-orphan")
