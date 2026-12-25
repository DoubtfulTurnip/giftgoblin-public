"""
Users router - User profile management
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db

router = APIRouter()


@router.get("/")
async def list_users(db: Session = Depends(get_db)):
    """List all users (for admin/sharing)"""
    return {"message": "List users endpoint - To be implemented"}


@router.get("/{user_id}")
async def get_user(user_id: int, db: Session = Depends(get_db)):
    """Get user profile"""
    return {"message": f"Get user {user_id} endpoint - To be implemented"}


@router.put("/{user_id}")
async def update_user(user_id: int, db: Session = Depends(get_db)):
    """Update user profile"""
    return {"message": f"Update user {user_id} endpoint - To be implemented"}


@router.get("/{user_id}/wishlists")
async def get_user_wishlists(user_id: int, db: Session = Depends(get_db)):
    """Get user's wishlists"""
    return {"message": f"Get user {user_id} wishlists - To be implemented"}


@router.get("/{user_id}/achievements")
async def get_user_achievements(user_id: int, db: Session = Depends(get_db)):
    """Get user's achievements"""
    return {"message": f"Get user {user_id} achievements - To be implemented"}
