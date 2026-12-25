"""
Wishlist sharing model
"""

from sqlalchemy import Column, Integer, ForeignKey, Boolean, DateTime, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.db.session import Base


class SharePermission(str, enum.Enum):
    """Share permission levels"""
    VIEW = "view"  # Can only view the wishlist
    PURCHASE = "purchase"  # Can view and mark items as purchased
    EDIT = "edit"  # Can view, purchase, and edit items


class WishlistShare(Base):
    """Wishlist sharing model"""
    __tablename__ = "wishlist_shares"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # References
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False)
    shared_with_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Permissions
    permission = Column(Enum(SharePermission), default=SharePermission.PURCHASE)
    
    # Settings
    notify_on_update = Column(Boolean, default=True)
    
    # Timestamps
    shared_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    wishlist = relationship("Wishlist", back_populates="shares")
    shared_with = relationship("User", foreign_keys=[shared_with_id], back_populates="shared_with_me")
    
    def __repr__(self):
        return f"<WishlistShare(id={self.id}, wishlist_id={self.wishlist_id}, shared_with_id={self.shared_with_id})>"
