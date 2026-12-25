from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.achievement import Achievement, UserAchievement
from app.core.groups import shares_group

router = APIRouter()


@router.get("/")
async def list_achievements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all achievements with user progress."""
    achievements = db.query(Achievement).all()
    user_achievements = db.query(UserAchievement).filter(
        UserAchievement.user_id == current_user.id
    ).all()
    
    # Create lookup for user progress
    progress_map = {ua.achievement_id: ua for ua in user_achievements}
    
    return [
        {
            "id": ach.id,
            "name": ach.name,
            "description": ach.description,
            "icon": ach.icon,
            "category": ach.category,
            "tier": ach.tier,
            "points": ach.points,
            "is_hidden": ach.is_hidden,
            "requirement_value": ach.requirement_value,
            "progress": progress_map[ach.id].progress if ach.id in progress_map else 0,
            "is_completed": progress_map[ach.id].is_completed if ach.id in progress_map else False,
            "completed_at": progress_map[ach.id].completed_at if ach.id in progress_map else None
        }
        for ach in achievements
        if not ach.is_hidden or (ach.id in progress_map and progress_map[ach.id].is_completed)
    ]


@router.get("/me")
async def get_my_achievements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current user's completed achievements."""
    user_achievements = db.query(UserAchievement).filter(
        UserAchievement.user_id == current_user.id,
        UserAchievement.is_completed == True
    ).all()
    
    return [
        {
            "achievement": {
                "id": ua.achievement.id,
                "name": ua.achievement.name,
                "description": ua.achievement.description,
                "icon": ua.achievement.icon,
                "category": ua.achievement.category,
                "tier": ua.achievement.tier,
                "points": ua.achievement.points
            },
            "completed_at": ua.completed_at
        }
        for ua in user_achievements
    ]


@router.get("/user/{user_id}")
async def get_user_achievements(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a user's completed achievements. Visible to group members and admins."""
    if current_user.id != user_id and not current_user.is_admin:
        if not shares_group(db, current_user.id, user_id):
            raise HTTPException(status_code=403, detail="Not authorised")
    user_achievements = (
        db.query(UserAchievement)
        .filter(
            UserAchievement.user_id == user_id,
            UserAchievement.is_completed == True,
        )
        .all()
    )
    return [
        {
            "name": ua.achievement.name,
            "icon": ua.achievement.icon,
            "tier": ua.achievement.tier,
            "points": ua.achievement.points,
            "completed_at": ua.completed_at,
        }
        for ua in user_achievements
    ]


@router.get("/stats")
async def get_achievement_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get achievement statistics for the current user."""
    total_achievements = db.query(Achievement).count()
    completed = db.query(UserAchievement).filter(
        UserAchievement.user_id == current_user.id,
        UserAchievement.is_completed == True
    ).count()
    
    total_points = db.query(Achievement).with_entities(
        func.sum(Achievement.points)
    ).scalar() or 0
    
    earned_points = db.query(UserAchievement).join(Achievement).filter(
        UserAchievement.user_id == current_user.id,
        UserAchievement.is_completed == True
    ).with_entities(
        func.sum(Achievement.points)
    ).scalar() or 0
    
    return {
        "total_achievements": total_achievements,
        "completed_achievements": completed,
        "completion_percentage": (completed / total_achievements * 100) if total_achievements > 0 else 0,
        "total_points": total_points,
        "earned_points": earned_points
    }
