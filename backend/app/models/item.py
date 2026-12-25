"""
Item and ItemPriceHistory models for wishlist items
"""
from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.database import Base


class ItemPriority(str, enum.Enum):
    """Item priority levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    MUST_HAVE = "must_have"


class Item(Base):
    """Item model for wishlist items"""
    __tablename__ = "items"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Ownership
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id"), nullable=False)
    
    # Item details
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    url = Column(String, nullable=True)
    image_url = Column(String, nullable=True)
    
    # Pricing
    price = Column(Float, nullable=True)
    original_price = Column(Float, nullable=True)  # For tracking sales
    currency = Column(String(3), default="NZD")
    
    # Priority and status
    priority = Column(SQLEnum(ItemPriority), default=ItemPriority.MEDIUM)
    is_purchased = Column(Boolean, default=False)
    is_available = Column(Boolean, default=True)  # False if item out of stock/unavailable
    
    # Metadata
    quantity = Column(Integer, default=1)
    notes = Column(Text, nullable=True)  # Private notes for the item owner
    
    # Scraping
    last_scraped_at = Column(DateTime(timezone=True), nullable=True)
    scraping_enabled = Column(Boolean, default=True)
    scraping_error = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    owner = relationship("User", back_populates="items")
    wishlist = relationship("Wishlist", back_populates="items")
    purchases = relationship("Purchase", back_populates="item", cascade="all, delete-orphan")
    price_history = relationship("ItemPriceHistory", back_populates="item", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Item(id={self.id}, title={self.title}, price={self.price})>"
    
    @property
    def is_on_sale(self):
        """Check if item is currently on sale"""
        if self.original_price and self.price:
            return self.price < self.original_price
        return False
    
    @property
    def discount_percentage(self):
        """Calculate discount percentage if on sale"""
        if self.is_on_sale:
            return round(((self.original_price - self.price) / self.original_price) * 100, 2)
        return 0


class ItemPriceHistory(Base):
    """Price history for tracking item price changes"""
    __tablename__ = "item_price_history"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    
    # Price data
    price = Column(Float, nullable=False)
    currency = Column(String(3), default="NZD")
    is_available = Column(Boolean, default=True)
    
    # Timestamp
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    item = relationship("Item", back_populates="price_history")
    
    def __repr__(self):
        return f"<ItemPriceHistory(item_id={self.item_id}, price={self.price}, recorded_at={self.recorded_at})>"
