import html
import threading
from sqlalchemy import func
from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.mailer import send_email
from app.core.config import settings
from app.core.email_templates import group_added_email, group_invite_email
from app.models.group import Group, GroupMember, GroupInvite
from app.models.group_share import GroupShare
from app.models.wishlist import SharedList, WishList
from app.models.notification import Notification
from app.models.user import User

router = APIRouter()


def _notify_user_added_to_group(db: Session, target: User, group: Group, added_by_username: str) -> None:
    """Create in-app notification and send email when a user is added to a group."""
    if not getattr(target, 'notify_group_added', True):
        return
    try:
        db.add(Notification(
            user_id=target.id,
            title=f"You were added to \"{group.name}\"",
            body=f"{added_by_username} added you to the group \"{group.name}\".",
            link="/groups",
        ))
        db.commit()
    except Exception:
        pass

    if target.email:
        mail = group_added_email(
            target.full_name or target.username, added_by_username, group.name, settings.FRONTEND_URL
        )
        threading.Thread(
            target=send_email,
            args=(target.email, mail.subject, mail.text, mail.html),
            daemon=True,
        ).start()


def _propagate_group_shares(db: Session, group_id: int, new_user: User) -> None:
    """When a user joins a group, give them access to all wishlists shared at the group level."""
    group_shares = db.query(GroupShare).filter(GroupShare.group_id == group_id).all()
    for gs in group_shares:
        wishlist = db.query(WishList).filter(WishList.id == gs.wishlist_id).first()
        if not wishlist or wishlist.owner_id == new_user.id:
            continue
        already = db.query(SharedList).filter(
            SharedList.wishlist_id == gs.wishlist_id,
            SharedList.user_id == new_user.id,
        ).first()
        if not already:
            db.add(SharedList(wishlist_id=gs.wishlist_id, user_id=new_user.id, can_edit=gs.can_edit))
    db.commit()


def _propagate_public_wishlists(db: Session, group_id: int, new_user: User) -> None:
    """When a new member joins, give them access to all public wishlists owned by existing members.
    Also ensures a GroupShare record exists so future joins continue to propagate."""
    existing_member_ids = [
        m.user_id
        for m in db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
        if m.user_id != new_user.id
    ]
    for owner_id in existing_member_ids:
        public_wishlists = db.query(WishList).filter(
            WishList.owner_id == owner_id,
            WishList.is_public == True,
        ).all()
        for wl in public_wishlists:
            # Upsert GroupShare so future members also get access
            existing_gs = db.query(GroupShare).filter(
                GroupShare.group_id == group_id,
                GroupShare.wishlist_id == wl.id,
            ).first()
            if not existing_gs:
                db.add(GroupShare(group_id=group_id, wishlist_id=wl.id, shared_by_id=owner_id, can_edit=False))
            # Grant new member access
            already = db.query(SharedList).filter(
                SharedList.wishlist_id == wl.id,
                SharedList.user_id == new_user.id,
            ).first()
            if not already:
                db.add(SharedList(wishlist_id=wl.id, user_id=new_user.id, can_edit=False))
    db.commit()


def _get_group_or_404(db: Session, group_id: int) -> Group:
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return group


def _require_membership(db: Session, group_id: int, user_id: int) -> GroupMember:
    member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    return member


@router.get("/")
async def list_my_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List groups the current user belongs to or created."""
    memberships = db.query(GroupMember).filter(
        GroupMember.user_id == current_user.id
    ).all()
    group_ids = {m.group_id for m in memberships}

    # Also include groups created by user (creator may not always be a member)
    created = db.query(Group).filter(Group.created_by == current_user.id).all()
    for g in created:
        group_ids.add(g.id)

    groups = db.query(Group).filter(Group.id.in_(group_ids)).all()

    return [
        {
            "id": g.id,
            "name": g.name,
            "description": g.description,
            "member_count": len(g.members),
            "is_owner": g.created_by == current_user.id,
            "created_at": g.created_at,
        }
        for g in groups
    ]


@router.post("/")
async def create_group(
    name: str = Form(..., max_length=100),
    description: Optional[str] = Form(None, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new group. The creator is automatically added as a member."""
    existing = db.query(Group).filter(Group.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail="A group with this name already exists")

    group = Group(
        name=name,
        description=description,
        created_by=current_user.id,
    )
    db.add(group)
    db.flush()  # get group.id before adding member

    member = GroupMember(group_id=group.id, user_id=current_user.id)
    db.add(member)
    db.commit()
    db.refresh(group)

    return {
        "message": "Group created successfully",
        "group_id": group.id,
        "group": {
            "id": group.id,
            "name": group.name,
            "description": group.description,
            "member_count": 1,
            "is_owner": True,
            "created_at": group.created_at,
        },
    }


@router.get("/invites")
async def list_my_invites_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List pending group invites for the current user."""
    invites = (
        db.query(GroupInvite)
        .filter(GroupInvite.invited_user_id == current_user.id, GroupInvite.status == "pending")
        .order_by(GroupInvite.created_at.desc())
        .all()
    )
    return [
        {
            "id": inv.id,
            "group_id": inv.group_id,
            "group_name": inv.group.name,
            "invited_by": inv.invited_by.username,
            "created_at": inv.created_at,
        }
        for inv in invites
    ]


@router.post("/invites/{invite_id}/accept")
async def accept_group_invite_route(
    invite_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Accept a pending group invite."""
    from datetime import datetime, timezone
    invite = db.query(GroupInvite).filter(
        GroupInvite.id == invite_id,
        GroupInvite.invited_user_id == current_user.id,
        GroupInvite.status == "pending"
    ).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found or already responded")
    invite.status = "accepted"
    invite.responded_at = datetime.now(timezone.utc)
    existing = db.query(GroupMember).filter(
        GroupMember.group_id == invite.group_id,
        GroupMember.user_id == current_user.id
    ).first()
    if not existing:
        member = GroupMember(group_id=invite.group_id, user_id=current_user.id)
        db.add(member)
        db.commit()
        _propagate_group_shares(db, invite.group_id, current_user)
        _propagate_public_wishlists(db, invite.group_id, current_user)
        db.add(Notification(
            user_id=invite.invited_by_id,
            title=f"{current_user.username} accepted your invite",
            body=f"{current_user.username} has joined '{invite.group.name}'.",
            link="/groups",
        ))
        db.commit()
    return {"message": f"Joined '{invite.group.name}'!", "group_id": invite.group_id}


@router.post("/invites/{invite_id}/decline")
async def decline_group_invite_route(
    invite_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Decline a pending group invite."""
    from datetime import datetime, timezone
    invite = db.query(GroupInvite).filter(
        GroupInvite.id == invite_id,
        GroupInvite.invited_user_id == current_user.id,
        GroupInvite.status == "pending"
    ).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found or already responded")
    invite.status = "declined"
    invite.responded_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Invite declined"}


@router.get("/{group_id}")
async def get_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get group details and member list."""
    group = _get_group_or_404(db, group_id)

    is_owner = group.created_by == current_user.id
    is_member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id
    ).first() is not None

    if not (is_owner or is_member):
        raise HTTPException(status_code=403, detail="Not a member of this group")

    members = [
        {
            "user_id": m.user_id,
            "username": m.user.username,
            "full_name": m.user.full_name,
            "avatar_url": m.user.avatar_url,
            "email": m.user.email if is_owner else None,
            "joined_at": m.joined_at,
        }
        for m in group.members
    ]

    return {
        "id": group.id,
        "name": group.name,
        "description": group.description,
        "member_count": len(group.members),
        "is_owner": is_owner,
        "created_at": group.created_at,
        "members": members,
    }


@router.put("/{group_id}")
async def update_group(
    group_id: int,
    name: Optional[str] = Form(None, max_length=100),
    description: Optional[str] = Form(None, max_length=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update group name/description. Creator only."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can update it")

    if name is not None:
        existing = db.query(Group).filter(Group.name == name, Group.id != group_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="A group with this name already exists")
        group.name = name
    if description is not None:
        group.description = description

    db.commit()
    db.refresh(group)

    return {"message": "Group updated successfully"}


@router.delete("/{group_id}")
async def delete_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a group. Creator only."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can delete it")

    db.delete(group)
    db.commit()

    return {"message": "Group deleted successfully"}


@router.post("/{group_id}/members")
async def invite_group_member(
    group_id: int,
    username_or_email: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Invite a user to the group by username or email. Creator only. Creates a pending invite."""
    group = _get_group_or_404(db, group_id)
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group creator can invite members")

    # Resolve user by username or email
    target = (
        db.query(User).filter(User.username == username_or_email).first()
        or db.query(User).filter(func.lower(User.email) == username_or_email.lower()).first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="No GiftGoblin account found with that email or username. Make sure they have registered first.")

    existing = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == target.id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="User is already a member of this group")

    # Check for pending invite
    pending = db.query(GroupInvite).filter(
        GroupInvite.group_id == group_id,
        GroupInvite.invited_user_id == target.id,
        GroupInvite.status == "pending"
    ).first()
    if pending:
        raise HTTPException(status_code=400, detail="A pending invite already exists for this user")

    invite = GroupInvite(
        group_id=group_id,
        invited_user_id=target.id,
        invited_by_id=current_user.id,
        status="pending"
    )
    db.add(invite)

    # In-app notification to invited user
    db.add(Notification(
        user_id=target.id,
        title=f"Group invite: {group.name}",
        body=f"{current_user.username} has invited you to join the group '{html.escape(group.name)}'. Check Settings → Pending Invites.",
        link="/settings",
    ))
    db.commit()

    # Send invite email (non-blocking)
    if target.email:
        mail = group_invite_email(target.username, current_user.username, group.name, settings.FRONTEND_URL)
        threading.Thread(
            target=send_email,
            args=(target.email, mail.subject, mail.text, mail.html),
            daemon=True,
        ).start()

    return {"message": f"Invite sent to {target.username}"}


@router.delete("/{group_id}/members/{user_id}")
async def remove_group_member(
    group_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a member. Creator can remove anyone; members can remove themselves."""
    group = _get_group_or_404(db, group_id)

    is_creator = group.created_by == current_user.id
    is_self = current_user.id == user_id

    if not (is_creator or is_self):
        raise HTTPException(status_code=403, detail="Not authorized to remove this member")

    member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id
    ).first()
    if not member:
        raise HTTPException(status_code=404, detail="User is not a member of this group")

    db.delete(member)
    db.commit()

    return {"message": "Member removed from group"}


@router.get("/{group_id}/wishlists")
async def get_group_wishlists(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return wishlists shared with this group (from GroupShare records)."""
    group = _get_group_or_404(db, group_id)

    is_member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id
    ).first() is not None
    is_owner = group.created_by == current_user.id

    if not (is_member or is_owner):
        raise HTTPException(status_code=403, detail="Not a member of this group")

    group_shares = db.query(GroupShare).filter(GroupShare.group_id == group_id).all()

    result = []
    for gs in group_shares:
        wishlist = db.query(WishList).filter(WishList.id == gs.wishlist_id).first()
        if not wishlist:
            continue
        owner = db.query(User).filter(User.id == wishlist.owner_id).first()
        if not owner:
            continue
        item_count = len(wishlist.items)
        result.append({
            "id": wishlist.id,
            "name": wishlist.name,
            "description": wishlist.description,
            "owner": owner.username,
            "owner_full_name": owner.full_name,
            "owner_avatar_url": owner.avatar_url,
            "is_own": wishlist.owner_id == current_user.id,
            "item_count": item_count,
            "shared_at": gs.created_at,
        })

    # Sort: other people's wishlists first, then by owner name, then wishlist name
    result.sort(key=lambda w: (w["is_own"], w["owner_full_name"] or w["owner"], w["name"]))
    return result


@router.post("/{group_id}/leave")
async def leave_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Leave a group."""
    _get_group_or_404(db, group_id)
    member = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id
    ).first()
    if not member:
        raise HTTPException(status_code=404, detail="You are not a member of this group")

    db.delete(member)
    db.flush()  # Apply the delete before counting

    remaining = db.query(GroupMember).filter(GroupMember.group_id == group_id).count()
    if remaining == 0:
        group = _get_group_or_404(db, group_id)
        db.delete(group)
        db.commit()
        return {"message": "You have left the group. Since you were the last member, the group has been deleted.", "group_deleted": True}

    db.commit()
    return {"message": "Left the group", "group_deleted": False}
