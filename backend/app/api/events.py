from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.group import GroupMember, SecretSantaEvent, SecretSantaParticipant
from app.models.user import User

router = APIRouter()


@router.get("")
async def list_events(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    member_groups = db.query(GroupMember.group_id).filter(GroupMember.user_id == current_user.id)
    linked_events = db.query(SecretSantaParticipant.event_id).filter(
        SecretSantaParticipant.user_id == current_user.id,
        SecretSantaParticipant.status != "removed",
    )
    events = (
        db.query(SecretSantaEvent)
        .options(joinedload(SecretSantaEvent.group))
        .filter(or_(SecretSantaEvent.group_id.in_(member_groups), SecretSantaEvent.id.in_(linked_events)))
        .order_by(SecretSantaEvent.created_at.desc(), SecretSantaEvent.id.desc())
        .all()
    )
    member_group_ids = {g for (g,) in member_groups.all()}
    mine = {
        p.event_id: p.status
        for p in db.query(SecretSantaParticipant).filter(
            SecretSantaParticipant.user_id == current_user.id,
            SecretSantaParticipant.status != "removed",
        )
    }
    return [
        {
            "id": e.id,
            "name": e.name,
            "status": e.status,
            "budget": e.budget,
            "currency": e.currency,
            "draw_date": e.draw_date,
            "created_at": e.created_at,
            "group": {"id": e.group.id, "name": e.group.name},
            "is_organiser": e.group.created_by == current_user.id,
            "is_member": e.group_id in member_group_ids,
            "my_status": mine.get(e.id),
        }
        for e in events
    ]
