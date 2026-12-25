"""
Import all models here so Alembic can detect them
"""

from app.db.session import Base
from app.models.user import User
from app.models.wishlist import Wishlist, WishlistItem
from app.models.purchase import Purchase
from app.models.sharing import WishlistShare
from app.models.achievement import Achievement, UserAchievement

__all__ = [
    "Base",
    "User",
    "Wishlist",
    "WishlistItem",
    "Purchase",
    "WishlistShare",
    "Achievement",
    "UserAchievement",
]
