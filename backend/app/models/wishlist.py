from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class WishList(Base):
    __tablename__ = "wishlists"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    icon = Column(String(10), nullable=False, server_default="📋")
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    is_public = Column(Boolean, default=False)
    managed_for_name = Column(String(100), nullable=True)  # Optional: name of person this wishlist is managed for (e.g. a child)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    owner = relationship("User", back_populates="lists")
    items = relationship("Item", back_populates="wishlist", cascade="all, delete-orphan")
    shared_with = relationship("SharedList", back_populates="wishlist", cascade="all, delete-orphan")
    invites = relationship("ShareInvite", back_populates="wishlist", cascade="all, delete-orphan")
    suggestions = relationship("ItemSuggestion", back_populates="wishlist", cascade="all, delete-orphan")
    guest_shares = relationship("GuestWishlistShare", back_populates="wishlist", cascade="all, delete-orphan")


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    url = Column(String, nullable=True)
    image_url = Column(String, nullable=True)
    price = Column(Float, nullable=True)
    currency = Column(String, default="USD")
    priority = Column(Integer, default=3)  # 1=Low, 2=Medium, 3=High, 4=Urgent
    notes = Column(Text, nullable=True)
    quantity = Column(Integer, nullable=False, default=1)  # How many the person wants

    # Foreign keys
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # Purchase tracking (kept for compatibility)
    is_purchased = Column(Boolean, default=False)

    # Bought outside the app and recorded by the list owner or a co-owner
    bought_by_name = Column(String(100), nullable=True)
    bought_by_email = Column(String(254), nullable=True)
    bought_marked_at = Column(DateTime(timezone=True), nullable=True)
    bought_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Money goal fields
    item_type = Column(String, nullable=False, default='regular')  # 'regular' | 'money_goal' | 'voucher'
    goal_amount = Column(Float, nullable=True)
    hide_goal_progress = Column(Boolean, nullable=False, default=True)  # hides progress FROM OWNER (not contributors)
    contribution_end_date = Column(DateTime(timezone=True), nullable=True)  # contributions close after this date
    cap_at_goal = Column(Boolean, nullable=False, default=False)  # prevent contributions exceeding goal_amount

    # URL health tracking
    url_status = Column(String(16), nullable=True)      # 'ok', 'broken', 'redirect', or None (unchecked)
    url_last_checked = Column(DateTime(timezone=True), nullable=True)

    # Scraping failure tracking
    scraping_error = Column(Text, nullable=True)        # Last scraping error message; None means no error

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_price_check = Column(DateTime(timezone=True), nullable=True)

    price_fail_count = Column(Integer, nullable=False, default=0, server_default="0")
    price_fail_reason = Column(String(32), nullable=True)
    price_fail_since = Column(DateTime(timezone=True), nullable=True)
    price_warned_at = Column(DateTime(timezone=True), nullable=True)
    price_paused_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    wishlist = relationship("WishList", back_populates="items")
    owner = relationship("User", back_populates="items", foreign_keys=[owner_id])
    purchases = relationship("Purchase", back_populates="item", cascade="all, delete-orphan")
    reservations = relationship("ItemReservation", back_populates="item", cascade="all, delete-orphan")
    price_history = relationship("PriceHistory", back_populates="item", cascade="all, delete-orphan")
    guest_claims = relationship("GuestClaim", back_populates="item", cascade="all, delete-orphan")
    money_contributions = relationship("MoneyContribution", back_populates="item", cascade="all, delete-orphan")


class Purchase(Base):
    __tablename__ = "purchases"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    buyer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    purchased_at = Column(DateTime(timezone=True), server_default=func.now())
    purchase_price = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)

    # Note: regular/money_goal items are limited to one purchase record per buyer
    # (enforced in app/api/items.py), but voucher items allow multiple purchases
    # by the same buyer, so there is no DB-level unique constraint here.

    # Relationships
    item = relationship("Item", back_populates="purchases")
    buyer = relationship("User", back_populates="purchases")


class ItemReservation(Base):
    """Tracks which users intend to purchase an item (reservation/claiming)."""
    __tablename__ = "item_reservations"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)
    expiry_warning_sent_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("item_id", "user_id", name="uq_item_reservation"),)

    # Relationships
    item = relationship("Item", back_populates="reservations")
    user = relationship("User")


class ItemSuggestion(Base):
    """Gift suggestions added by group members — hidden from the list owner."""
    __tablename__ = "item_suggestions"

    id = Column(Integer, primary_key=True, index=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    suggested_by_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    url = Column(String(2048), nullable=True)
    image_url = Column(String(2048), nullable=True)
    price = Column(Float, nullable=True)
    currency = Column(String(3), default="USD")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    wishlist = relationship("WishList", back_populates="suggestions")
    suggested_by = relationship("User")


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    price = Column(Float, nullable=False)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    item = relationship("Item", back_populates="price_history")


class SharedList(Base):
    __tablename__ = "shared_lists"

    id = Column(Integer, primary_key=True, index=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    can_edit = Column(Boolean, default=False)
    permission_level = Column(String(20), nullable=False, default='viewer')  # 'viewer'|'editor'|'manager'
    shared_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    wishlist = relationship("WishList", back_populates="shared_with")
    user = relationship("User", back_populates="shared_lists")


class ShareInvite(Base):
    __tablename__ = "share_invites"

    id = Column(Integer, primary_key=True, index=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    token = Column(String, nullable=False, unique=True, index=True)
    can_edit = Column(Boolean, default=False)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    accepted_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    wishlist = relationship("WishList", back_populates="invites")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    accepted_by = relationship("User", foreign_keys=[accepted_by_user_id])


class ItemWatch(Base):
    """Tracks which users are watching an item for price drops."""
    __tablename__ = "item_watches"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_price = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    item = relationship("Item")
    user = relationship("User")

    __table_args__ = (UniqueConstraint("item_id", "user_id", name="uq_item_watch"),)


class GuestWishlistShare(Base):
    """A shareable link for unauthenticated guests to view and claim items."""
    __tablename__ = "guest_wishlist_shares"

    id = Column(Integer, primary_key=True, index=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(64), unique=True, nullable=False, index=True)
    label = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, nullable=False, default=True)
    secret_santa_participant_id = Column(
        Integer, ForeignKey("secret_santa_participants.id", ondelete="CASCADE"), nullable=True
    )

    # Relationships
    wishlist = relationship("WishList", back_populates="guest_shares")
    claims = relationship("GuestClaim", back_populates="share", cascade="all, delete-orphan")


class GuestClaim(Base):
    """A claim (reservation or purchase) made by an unauthenticated guest."""
    __tablename__ = "guest_claims"

    id = Column(Integer, primary_key=True, index=True)
    share_id = Column(Integer, ForeignKey("guest_wishlist_shares.id", ondelete="CASCADE"), nullable=False)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    claim_type = Column(String(16), nullable=False)  # 'reserve' or 'purchase'
    guest_name = Column(String(100), nullable=True)
    guest_session_token = Column(String(64), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    # Audit metadata
    ip_address = Column(String(45), nullable=True)   # IPv4 or IPv6
    user_agent = Column(String(512), nullable=True)
    management_link_saved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)  # only set while claim_type is 'reserve'

    __table_args__ = (UniqueConstraint("item_id", "guest_session_token", name="uq_guest_claims_item_session"),)

    # Relationships
    share = relationship("GuestWishlistShare", back_populates="claims")
    item = relationship("Item", back_populates="guest_claims")


class MoneyContribution(Base):
    """A monetary contribution toward a money_goal item."""
    __tablename__ = "money_contributions"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    guest_session_token = Column(String(64), nullable=True)
    guest_name = Column(String(100), nullable=True)
    # Which guest link a guest contribution came through (null for signed-in contributors)
    share_id = Column(Integer, ForeignKey("guest_wishlist_shares.id", ondelete="SET NULL"), nullable=True)
    amount = Column(Float, nullable=False)
    message = Column(Text, nullable=True)
    is_anonymous = Column(Boolean, nullable=False, default=False)
    contributed_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    item = relationship("Item", back_populates="money_contributions")
    user = relationship("User", foreign_keys=[user_id])
