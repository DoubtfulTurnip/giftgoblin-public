"""
Purchase model for tracking gift purchases
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Purchase(Base):
    """Purchase model for tracking who bought what"""
    __tablename__ = "purchases"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign keys
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Purchase details
    price_paid = Column(Float, nullable=True)  # Actual price paid
    currency = Column(String(3), default="NZD")
    quantity = Column(Integer, default=1)
    
    # Status
    is_gifted = Column(Boolean, default=False)  # Has the gift been given?
    
    # Notes
    notes = Column(String, nullable=True)  # Private notes for the buyer
    
    # Timestamps
    purchased_at = Column(DateTime(timezone=True), server_default=func.now())
    gifted_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    item = relationship("Item", back_populates="purchases")
    buyer = relationship("User", back_populates="purchases")
    
    def __repr__(self):
        return f"<Purchase(id={self.id}, item_id={self.item_id}, buyer_id={self.buyer_id})>"
