"""
List and ListShare models for organizing items
"""
from sqlalchemy import Column, String, Text, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid
import enum

from app.database import Base


class SharePermission(str, enum.Enum):
    """
    List sharing permission levels
    """
    VIEW = "view"  # Can view items
    PURCHASE = "purchase"  # Can mark items as purchased


class List(Base):
    """
    List model for organizing items into collections
    """
    __tablename__ = "lists"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # List details
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    
    # Privacy settings
    is_public = Column(Boolean, default=False, nullable=False)
    share_token = Column(String(64), unique=True, nullable=True, index=True)  # For sharing via link
    
    # Metadata
    icon = Column(String(50), nullable=True)  # Emoji or icon identifier
    color = Column(String(7), nullable=True)  # Hex color code
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    owner = relationship("User", back_populates="lists_owned")
    items = relationship("Item", back_populates="list", cascade="all, delete-orphan")
    shares = relationship("ListShare", back_populates="list", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<List(id={self.id}, name={self.name}, owner_id={self.owner_id})>"


class ListShare(Base):
    """
    ListShare model for sharing lists with other users
    """
    __tablename__ = "list_shares"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    list_id = Column(String(36), ForeignKey("lists.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Permission level
    permission = Column(Enum(SharePermission), default=SharePermission.VIEW, nullable=False)
    
    # Timestamps
    shared_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    list = relationship("List", back_populates="shares")
    user = relationship("User", back_populates="shared_lists")
    
    def __repr__(self):
        return f"<ListShare(id={self.id}, list_id={self.list_id}, user_id={self.user_id}, permission={self.permission})>"
