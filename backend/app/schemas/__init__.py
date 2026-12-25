"""
Pydantic schemas for API request/response validation
"""
# User schemas
from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime, date


class UserBase(BaseModel):
    email: EmailStr
    username: str


class UserCreate(UserBase):
    password: str


class UserResponse(UserBase):
    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    avatar_url: Optional[str] = None
    birthday: Optional[date] = None
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Item schemas
class ItemBase(BaseModel):
    title: str
    description: Optional[str] = None
    url: Optional[str] = None
    price: Optional[float] = None
    priority: str = "medium"


class ItemCreate(ItemBase):
    wishlist_id: int


class ItemResponse(ItemBase):
    id: int
    owner_id: int
    wishlist_id: int
    is_purchased: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Wishlist schemas
class WishlistBase(BaseModel):
    title: str
    description: Optional[str] = None
    is_public: bool = False


class WishlistCreate(WishlistBase):
    pass


class WishlistResponse(WishlistBase):
    id: int
    owner_id: int
    created_at: datetime
    
    class Config:
        from_attributes = True


# TODO: Add more schemas for purchases, achievements, etc.
