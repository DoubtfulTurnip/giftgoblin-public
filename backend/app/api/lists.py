from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime
import secrets
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.config import settings
from app.core.validators import validate_safe_url
from app.models.user import User
from app.models.wishlist import WishList, Item, ItemSuggestion, ItemReservation, Purchase, SharedList, ShareInvite, ItemWatch, GuestWishlistShare, GuestClaim, MoneyContribution
from app.models.group import Group, GroupMember
from app.models.group_share import GroupShare
from app.api.items import bought_fields
from app.core.reservations import iso as iso_dt
from typing import Optional, List

router = APIRouter()


def _shares_group(db: Session, owner_id: int, viewer_id: int) -> bool:
    """Returns True if two users share at least one group."""
    if owner_id == viewer_id:
        return True
    owner_groups = db.query(GroupMember.group_id).filter(GroupMember.user_id == owner_id).subquery()
    return db.query(GroupMember).filter(
        GroupMember.group_id.in_(owner_groups),
        GroupMember.user_id == viewer_id
    ).first() is not None


def _get_wishlist_or_404(db: Session, wishlist_id: int) -> WishList:
    wishlist = db.query(WishList).filter(WishList.id == wishlist_id).first()
    if not wishlist:
        raise HTTPException(status_code=404, detail="Wishlist not found")
    return wishlist


def _get_share_record(db: Session, wishlist_id: int, user_id: int) -> Optional[SharedList]:
    return db.query(SharedList).filter(
        SharedList.wishlist_id == wishlist_id,
        SharedList.user_id == user_id
    ).first()


def _get_permission(db: Session, wishlist: WishList, user_id: int) -> Optional[str]:
    """Returns 'owner'|'manager'|'editor'|'viewer'|None."""
    if wishlist.owner_id == user_id:
        return 'owner'
    share = _get_share_record(db, wishlist.id, user_id)
    return share.permission_level if share else None


def _get_invite_or_404(db: Session, token: str) -> ShareInvite:
    invite = db.query(ShareInvite).filter(ShareInvite.token == token).first()
    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")
    return invite


ALLOWED_ICONS = {
    "📋", "🎁", "🎂", "🎮", "📚", "👗", "🏠", "✈️", "🍕", "💻",
    "🎵", "🌸", "⚽", "🧸", "💄", "🎨", "🏋️", "🍫", "🎧", "📷",
    "🌿", "🧩", "🛒", "🎯",
}


@router.post("/")
async def create_wishlist(
    name: str = Form(...),
    description: Optional[str] = Form(None),
    icon: Optional[str] = Form(None, max_length=10),
    is_public: bool = Form(False),
    managed_for_name: Optional[str] = Form(None, max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new wishlist."""
    resolved_icon = icon if icon and icon in ALLOWED_ICONS else "📋"
    wishlist = WishList(
        name=name,
        description=description,
        icon=resolved_icon,
        is_public=is_public,
        managed_for_name=managed_for_name or None,
        owner_id=current_user.id
    )
    
    db.add(wishlist)
    db.commit()
    db.refresh(wishlist)

    if is_public:
        _share_with_all_user_groups(db, wishlist.id, current_user.id)
        db.commit()

    # Trigger achievement check
    new_achievements = []
    try:
        from app.services.achievement_service import check_and_award
        new_achievements = check_and_award(db, current_user.id)
    except Exception:
        pass

    # Seasonal achievement checks
    try:
        from app.services.achievement_service import (
            check_new_year_achievement, check_christmas_list_achievement, check_valentine_achievement
        )
        new_achievements.extend(check_new_year_achievement(db, current_user.id, current_user))
        new_achievements.extend(check_christmas_list_achievement(db, current_user.id, current_user))
        new_achievements.extend(check_valentine_achievement(db, current_user.id, current_user))
    except Exception:
        pass

    return {"message": "Wishlist created successfully", "wishlist_id": wishlist.id, "new_achievements": new_achievements}


@router.get("/")
async def list_my_wishlists(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all wishlists owned by the current user."""
    wishlists = (
        db.query(WishList)
        .filter(WishList.owner_id == current_user.id)
        .order_by(WishList.updated_at.desc().nullslast())
        .all()
    )

    result = []
    for wl in wishlists:
        group_shares = (
            db.query(GroupShare, Group)
            .join(Group, Group.id == GroupShare.group_id)
            .filter(GroupShare.wishlist_id == wl.id)
            .all()
        )
        has_active_invite = db.query(ShareInvite).filter(
            ShareInvite.wishlist_id == wl.id,
            ShareInvite.revoked_at.is_(None),
            ShareInvite.accepted_at.is_(None),
        ).first() is not None
        has_active_guest = db.query(GuestWishlistShare).filter(
            GuestWishlistShare.wishlist_id == wl.id,
            GuestWishlistShare.is_active.is_(True),
        ).first() is not None
        result.append({
            "id": wl.id,
            "name": wl.name,
            "description": wl.description,
            "icon": wl.icon or "📋",
            "is_public": wl.is_public,
            "managed_for_name": wl.managed_for_name,
            "item_count": len(wl.items),
            "created_at": wl.created_at,
            "has_active_invite": has_active_invite,
            "has_active_guest": has_active_guest,
            "group_shares": [
                {"group_id": gs.group_id, "group_name": g.name}
                for gs, g in group_shares
            ],
        })
    return result


@router.get("/shared")
async def list_shared_wishlists(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all wishlists shared with the current user."""
    shared = db.query(SharedList).filter(SharedList.user_id == current_user.id).all()
    
    return [
        {
            "id": s.wishlist.id,
            "name": s.wishlist.name,
            "description": s.wishlist.description,
            "icon": s.wishlist.icon or "📋",
            "owner": s.wishlist.owner.username,
            "can_edit": s.permission_level in ('editor', 'manager'),
            "permission_level": s.permission_level,
            "shared_at": s.shared_at
        }
        for s in shared
    ]


@router.get("/invites/{token}")
async def get_invite_details(
    token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get details about a share invite for the current user."""
    invite = _get_invite_or_404(db, token)

    if invite.revoked_at is not None:
        raise HTTPException(status_code=410, detail="Invite has been revoked")

    if invite.accepted_at is not None:
        raise HTTPException(status_code=410, detail="Invite has already been used")

    wishlist = invite.wishlist

    if wishlist.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="Owners cannot accept their own invite")

    existing_share = _get_share_record(db, wishlist.id, current_user.id)

    return {
        "id": invite.id,
        "token": invite.token,
        "wishlist_id": wishlist.id,
        "wishlist_name": wishlist.name,
        "wishlist_description": wishlist.description,
        "owner": wishlist.owner.username,
        "can_edit": invite.can_edit,
        "already_shared": existing_share is not None,
        "created_at": invite.created_at,
    }


@router.post("/invites/{token}/accept")
async def accept_invite(
    token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Accept a share invite and attach the wishlist to the current user."""
    invite = _get_invite_or_404(db, token)

    if invite.revoked_at is not None:
        raise HTTPException(status_code=410, detail="Invite has been revoked")

    if invite.accepted_at is not None:
        raise HTTPException(status_code=410, detail="Invite has already been used")

    wishlist = invite.wishlist

    if wishlist.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="Owners cannot accept their own invite")

    existing_share = _get_share_record(db, wishlist.id, current_user.id)
    if existing_share:
        invite.accepted_by_user_id = current_user.id
        invite.accepted_at = datetime.utcnow()
        db.commit()
        return {"message": "Wishlist was already shared with you", "wishlist_id": wishlist.id}

    shared = SharedList(
        wishlist_id=wishlist.id,
        user_id=current_user.id,
        can_edit=invite.can_edit,
        permission_level='editor' if invite.can_edit else 'viewer',
    )
    invite.accepted_by_user_id = current_user.id
    invite.accepted_at = datetime.utcnow()

    db.add(shared)
    db.commit()

    return {"message": "Invite accepted successfully", "wishlist_id": wishlist.id}


@router.get("/{wishlist_id}")
async def get_wishlist(
    wishlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get wishlist details with items."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    
    # Check permissions
    is_owner = wishlist.owner_id == current_user.id
    share_record = _get_share_record(db, wishlist_id, current_user.id)
    is_shared = share_record is not None
    
    if not (is_owner or is_shared or (wishlist.is_public and _shares_group(db, wishlist.owner_id, current_user.id))):
        raise HTTPException(status_code=403, detail="Not authorized")

    can_edit_items = is_owner or bool(share_record and share_record.permission_level in ('editor', 'manager'))

    # Pre-fetch watches for this wishlist to avoid N+1 queries
    watched_item_ids = {
        w.item_id for w in db.query(ItemWatch).filter(
            ItemWatch.user_id == current_user.id,
            ItemWatch.item_id.in_([i.id for i in wishlist.items])
        ).all()
    }

    # Pre-fetch exchange rates once per request if user has a currency preference
    from app.core.currency import get_exchange_rates, convert_price
    preferred_currency = (current_user.preferred_currency or "").upper()

    # Get items (hide purchase status from owner)
    items = []
    for item in wishlist.items:
        total_reserved = sum(r.quantity for r in item.reservations)
        total_reserved += sum(c.quantity for c in item.guest_claims if c.claim_type == "reserve")
        total_purchased = sum(p.quantity for p in item.purchases)
        total_purchased += sum(c.quantity for c in item.guest_claims if c.claim_type == "purchase")
        quantity_available = max(0, item.quantity - total_reserved - total_purchased)
        my_reservation = next((r for r in item.reservations if r.user_id == current_user.id), None)
        my_purchase = next((p for p in item.purchases if p.buyer_id == current_user.id), None)
        from datetime import datetime, timezone as _tz
        contributions_total = sum(c.amount for c in item.money_contributions)
        contributions_count = len(item.money_contributions)
        my_contribution_amount = sum(c.amount for c in item.money_contributions if c.user_id == current_user.id)
        # hide_goal_progress hides progress FROM THE OWNER (not contributors).
        # Contributors always see progress. Owner sees it only if opted-in or end date passed.
        end_date_passed = (
            item.contribution_end_date is not None and
            datetime.now(_tz.utc) >= item.contribution_end_date
        )
        owner_can_see_progress = (not item.hide_goal_progress) or end_date_passed
        item_data = {
            "id": item.id,
            "title": item.title,
            "description": item.description,
            "url": item.url,
            "image_url": item.image_url,
            "price": item.price,
            "currency": item.currency,
            "priority": item.priority,
            "quantity": item.quantity,
            "notes": item.notes,
            "is_purchased": item.is_purchased if not is_owner else False,
            "is_watched": item.id in watched_item_ids,
            "last_price_check": item.last_price_check.isoformat() if item.last_price_check else None,
            "scraping_error": item.scraping_error if is_owner else None,
            "created_at": item.created_at,
            # Claim data — hidden from list owner (surprise preservation)
            "quantity_reserved": total_reserved if not is_owner else None,
            "quantity_purchased": total_purchased if not is_owner else None,
            "quantity_available": quantity_available if not is_owner else None,
            "my_reservation_quantity": my_reservation.quantity if (my_reservation and not is_owner) else 0,
            "my_reservation_expires_at": iso_dt(my_reservation.expires_at) if (my_reservation and not is_owner) else None,
            "my_purchase_quantity": my_purchase.quantity if (my_purchase and not is_owner) else 0,
            "is_fully_claimed": ((quantity_available <= 0 or item.bought_marked_at is not None) and item.item_type != 'voucher') if not is_owner else False,
            **bought_fields(item, can_edit_items, current_user.id),
            # Money goal fields
            "item_type": item.item_type or 'regular',
            "goal_amount": item.goal_amount,
            "hide_goal_progress": item.hide_goal_progress if item.hide_goal_progress is not None else True,
            "contribution_end_date": item.contribution_end_date.isoformat() if item.contribution_end_date else None,
            "cap_at_goal": item.cap_at_goal if item.cap_at_goal is not None else False,
            # Contribution totals: always shown to contributors; shown to owner only if opted-in or end date passed
            "contributions_total": contributions_total if (not is_owner or owner_can_see_progress) else None,
            "contributions_count": contributions_count if (not is_owner or owner_can_see_progress) else None,
            "my_contribution_amount": my_contribution_amount if not is_owner else None,
            # Individual contribution details never sent to owner — gifts should be a surprise
        }

        if item.item_type == 'voucher' and not is_owner:
            item_data["purchase_count"] = len(item.purchases)
            item_data["purchase_history"] = [
                {"purchased_at": p.purchased_at.isoformat() if p.purchased_at else None, "quantity": p.quantity}
                for p in sorted(item.purchases, key=lambda p: p.purchased_at or 0, reverse=True)
            ]

        # Currency conversion — show price in user's preferred currency
        item_currency = (item.currency or "USD").upper()
        if item.price and preferred_currency and preferred_currency != item_currency:
            try:
                rates = await get_exchange_rates(item_currency)
                if rates:
                    converted = convert_price(item.price, item_currency, preferred_currency, rates)
                    if converted is not None:
                        item_data["converted_price"] = converted
                        item_data["display_currency"] = preferred_currency
            except Exception:
                pass  # Graceful fallback: item shows in its original currency

        items.append(item_data)
    
    # Group shares — only expose to the owner
    group_shares_data = []
    if is_owner:
        group_shares = (
            db.query(GroupShare, Group)
            .join(Group, Group.id == GroupShare.group_id)
            .filter(GroupShare.wishlist_id == wishlist_id)
            .all()
        )
        group_shares_data = [
            {"group_id": gs.group_id, "group_name": g.name}
            for gs, g in group_shares
        ]

    return {
        "id": wishlist.id,
        "name": wishlist.name,
        "description": wishlist.description,
        "icon": wishlist.icon or "📋",
        "is_public": wishlist.is_public,
        "managed_for_name": wishlist.managed_for_name,
        "owner": wishlist.owner.username,
        "owner_id": wishlist.owner_id,
        "is_owner": is_owner,
        "can_edit": can_edit_items,
        "permission_level": _get_permission(db, wishlist, current_user.id),
        "items": items,
        "created_at": wishlist.created_at,
        "group_shares": group_shares_data,
    }


@router.get("/{wishlist_id}/invites")
async def list_wishlist_invites(
    wishlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List active and used invites for a wishlist."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    invites = db.query(ShareInvite).filter(ShareInvite.wishlist_id == wishlist_id).order_by(ShareInvite.created_at.desc()).all()

    return [
        {
            "id": invite.id,
            "token": invite.token,
            "invite_url": f"{settings.FRONTEND_URL.rstrip('/')}/invite/{invite.token}",
            "can_edit": invite.can_edit,
            "created_at": invite.created_at,
            "accepted_at": invite.accepted_at,
            "revoked_at": invite.revoked_at,
        }
        for invite in invites
    ]


@router.post("/{wishlist_id}/invites")
async def create_wishlist_invite(
    wishlist_id: int,
    can_edit: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a one-time invite link for a wishlist."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    invite = ShareInvite(
        wishlist_id=wishlist_id,
        token=secrets.token_urlsafe(24),
        can_edit=can_edit,
        created_by_user_id=current_user.id,
    )

    db.add(invite)
    db.commit()
    db.refresh(invite)

    return {
        "id": invite.id,
        "token": invite.token,
        "invite_url": f"{settings.FRONTEND_URL.rstrip('/')}/invite/{invite.token}",
        "can_edit": invite.can_edit,
        "created_at": invite.created_at,
    }


@router.put("/{wishlist_id}")
async def update_wishlist(
    wishlist_id: int,
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    icon: Optional[str] = Form(None, max_length=10),
    is_public: Optional[bool] = Form(None),
    managed_for_name: Optional[str] = Form(None, max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a wishlist."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    was_public = wishlist.is_public
    if name is not None:
        wishlist.name = name
    if description is not None:
        wishlist.description = description
    if icon is not None and icon in ALLOWED_ICONS:
        wishlist.icon = icon
    if is_public is not None:
        wishlist.is_public = is_public
    if managed_for_name is not None:
        wishlist.managed_for_name = managed_for_name or None

    db.commit()
    db.refresh(wishlist)

    # Auto-share with all groups when enabling the "share with groups" flag
    if is_public and not was_public:
        _share_with_all_user_groups(db, wishlist_id, current_user.id)
        db.commit()

    return {"message": "Wishlist updated successfully"}


@router.delete("/{wishlist_id}")
async def delete_wishlist(
    wishlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a wishlist."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    
    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    db.delete(wishlist)
    db.commit()
    
    return {"message": "Wishlist deleted successfully"}


@router.post("/{wishlist_id}/share")
async def share_wishlist(
    wishlist_id: int,
    user_id: int = Form(...),
    can_edit: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Share a wishlist with another user."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    
    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot share a wishlist with yourself")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if already shared
    existing = _get_share_record(db, wishlist_id, user_id)
    
    if existing:
        raise HTTPException(status_code=400, detail="Already shared with this user")
    
    shared = SharedList(
        wishlist_id=wishlist_id,
        user_id=user_id,
        can_edit=can_edit
    )
    
    db.add(shared)
    db.commit()
    
    return {"message": "Wishlist shared successfully"}


def _share_with_all_user_groups(db: Session, wishlist_id: int, user_id: int) -> None:
    """Share wishlist with all groups the user belongs to.
    Creates GroupShare + SharedList records so the wishlist appears in each group's wishlists tab
    and all current members gain view access.
    """
    memberships = db.query(GroupMember).filter(GroupMember.user_id == user_id).all()
    for membership in memberships:
        group_id = membership.group_id
        # Upsert GroupShare
        existing_gs = db.query(GroupShare).filter(
            GroupShare.group_id == group_id,
            GroupShare.wishlist_id == wishlist_id,
        ).first()
        if not existing_gs:
            db.add(GroupShare(group_id=group_id, wishlist_id=wishlist_id, shared_by_id=user_id, can_edit=False))
        # Create SharedList for each member (excluding owner)
        group_members = db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
        for member in group_members:
            if member.user_id == user_id:
                continue
            existing_sl = db.query(SharedList).filter(
                SharedList.wishlist_id == wishlist_id,
                SharedList.user_id == member.user_id,
            ).first()
            if not existing_sl:
                db.add(SharedList(wishlist_id=wishlist_id, user_id=member.user_id, can_edit=False))


@router.post("/{wishlist_id}/share-with-group/{group_id}")
async def share_wishlist_with_group(
    wishlist_id: int,
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Share a wishlist with every member of a group (owner must be a member)."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    # Verify the current user belongs to this group
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You are not a member of this group")

    members = db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
    added, skipped = 0, 0
    for member in members:
        if member.user_id == current_user.id:
            continue  # Don't share with yourself
        existing = _get_share_record(db, wishlist_id, member.user_id)
        if existing:
            skipped += 1
            continue
        db.add(SharedList(wishlist_id=wishlist_id, user_id=member.user_id, can_edit=False))
        added += 1

    # Record the group-level share so future members get it automatically
    existing_gs = db.query(GroupShare).filter(
        GroupShare.group_id == group_id,
        GroupShare.wishlist_id == wishlist_id,
    ).first()
    if not existing_gs:
        db.add(GroupShare(
            group_id=group_id,
            wishlist_id=wishlist_id,
            shared_by_id=current_user.id,
            can_edit=False,
        ))
    db.commit()
    return {
        "message": f"Shared with {added} member(s) of '{group.name}'",
        "added": added,
        "skipped": skipped,
    }


@router.post("/bulk-share-with-group/{group_id}")
async def bulk_share_wishlists_with_group(
    group_id: int,
    wishlist_ids: List[int] = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Share multiple owned wishlists with a group in one request."""
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    membership = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You are not a member of this group")

    members = db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
    results = []
    for wl_id in wishlist_ids:
        wl = db.query(WishList).filter(
            WishList.id == wl_id,
            WishList.owner_id == current_user.id,
        ).first()
        if not wl:
            results.append({"wishlist_id": wl_id, "status": "not_found"})
            continue

        added, skipped = 0, 0
        for member in members:
            if member.user_id == current_user.id:
                continue
            if _get_share_record(db, wl_id, member.user_id):
                skipped += 1
            else:
                db.add(SharedList(wishlist_id=wl_id, user_id=member.user_id, can_edit=False))
                added += 1

        existing_gs = db.query(GroupShare).filter(
            GroupShare.group_id == group_id,
            GroupShare.wishlist_id == wl_id,
        ).first()
        if not existing_gs:
            db.add(GroupShare(
                group_id=group_id,
                wishlist_id=wl_id,
                shared_by_id=current_user.id,
                can_edit=False,
            ))
        db.commit()
        results.append({"wishlist_id": wl_id, "status": "ok", "added": added, "skipped": skipped})

    total_shared = sum(1 for r in results if r["status"] == "ok")
    return {"group_name": group.name, "total": total_shared, "results": results}


@router.delete("/{wishlist_id}/share-with-group/{group_id}")
async def unshare_wishlist_with_group(
    wishlist_id: int,
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a group-level share: revoke access from all members who got it via this group."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    # Remove the group-level share record
    gs = db.query(GroupShare).filter(
        GroupShare.group_id == group_id,
        GroupShare.wishlist_id == wishlist_id,
    ).first()
    if gs:
        db.delete(gs)

    # Revoke individual SharedList records for all group members (except owner)
    members = db.query(GroupMember).filter(GroupMember.group_id == group_id).all()
    removed = 0
    for member in members:
        if member.user_id == current_user.id:
            continue
        share = _get_share_record(db, wishlist_id, member.user_id)
        if share:
            db.delete(share)
            removed += 1

    db.commit()
    return {
        "message": f"Removed from group '{group.name}' ({removed} member(s) unshared)",
        "removed": removed,
    }


@router.delete("/{wishlist_id}/share/{user_id}")
async def unshare_wishlist(
    wishlist_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove sharing of a wishlist."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    
    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    shared = _get_share_record(db, wishlist_id, user_id)
    
    if not shared:
        raise HTTPException(status_code=404, detail="Share not found")
    
    db.delete(shared)
    db.commit()
    
    return {"message": "Sharing removed"}


@router.delete("/{wishlist_id}/invites/{invite_id}")
async def revoke_wishlist_invite(
    wishlist_id: int,
    invite_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Revoke an invite link."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    invite = db.query(ShareInvite).filter(
        ShareInvite.id == invite_id,
        ShareInvite.wishlist_id == wishlist_id
    ).first()

    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")

    if invite.revoked_at is None:
        invite.revoked_at = datetime.utcnow()
        db.commit()

    return {"message": "Invite revoked"}

# ── Gift Suggestions ──────────────────────────────────────────────────────────

@router.post("/{wishlist_id}/suggestions")
async def add_suggestion(
    wishlist_id: int,
    title: str = Form(..., max_length=500),
    description: Optional[str] = Form(None, max_length=1000),
    url: Optional[str] = Form(None, max_length=2048),
    image_url: Optional[str] = Form(None, max_length=2048),
    price: Optional[float] = Form(None),
    currency: Optional[str] = Form("USD", max_length=3),
    notes: Optional[str] = Form(None, max_length=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a gift suggestion to a wishlist. Hidden from the list owner."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id == current_user.id:
        raise HTTPException(status_code=403, detail="You cannot add suggestions to your own wishlist")

    validate_safe_url(url)
    validate_safe_url(image_url)

    # Must share a group with the list owner
    if not _shares_group(db, wishlist.owner_id, current_user.id):
        raise HTTPException(status_code=403, detail="You must be in a group with the list owner to add suggestions")

    suggestion = ItemSuggestion(
        wishlist_id=wishlist_id,
        suggested_by_id=current_user.id,
        title=title,
        description=description,
        url=url,
        image_url=image_url,
        price=price,
        currency=currency or "USD",
        notes=notes,
    )
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)

    return {
        "message": "Suggestion added",
        "suggestion": {
            "id": suggestion.id,
            "wishlist_id": suggestion.wishlist_id,
            "suggested_by_id": suggestion.suggested_by_id,
            "title": suggestion.title,
            "description": suggestion.description,
            "url": suggestion.url,
            "image_url": suggestion.image_url,
            "price": suggestion.price,
            "currency": suggestion.currency,
            "notes": suggestion.notes,
            "created_at": suggestion.created_at,
        }
    }


@router.get("/{wishlist_id}/suggestions")
async def get_suggestions(
    wishlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get gift suggestions for a wishlist. Returns empty list to the list owner (surprise preservation)."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)

    # Surprise preservation: list owner cannot see suggestions
    if wishlist.owner_id == current_user.id:
        return []

    # Must share a group with the list owner to see suggestions
    if not _shares_group(db, wishlist.owner_id, current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")

    suggestions = db.query(ItemSuggestion).filter(
        ItemSuggestion.wishlist_id == wishlist_id
    ).order_by(ItemSuggestion.created_at.desc()).all()

    return [
        {
            "id": s.id,
            "wishlist_id": s.wishlist_id,
            "suggested_by_id": s.suggested_by_id,
            "title": s.title,
            "description": s.description,
            "url": s.url,
            "image_url": s.image_url,
            "price": s.price,
            "currency": s.currency,
            "notes": s.notes,
            "created_at": s.created_at,
        }
        for s in suggestions
    ]


@router.delete("/{wishlist_id}/suggestions/{suggestion_id}")
async def delete_suggestion(
    wishlist_id: int,
    suggestion_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a gift suggestion. Only the suggester or an admin can delete."""
    suggestion = db.query(ItemSuggestion).filter(
        ItemSuggestion.id == suggestion_id,
        ItemSuggestion.wishlist_id == wishlist_id,
    ).first()

    if not suggestion:
        raise HTTPException(status_code=404, detail="Suggestion not found")

    if suggestion.suggested_by_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Not authorized")

    db.delete(suggestion)
    db.commit()
    return {"message": "Suggestion deleted"}


@router.post("/{wishlist_id}/suggestions/{suggestion_id}/promote")
async def promote_suggestion(
    wishlist_id: int,
    suggestion_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Promote a suggestion to a real wishlist item. Only the list owner can do this."""
    from app.models.wishlist import Item as WishlistItem

    wishlist = _get_wishlist_or_404(db, wishlist_id)

    if wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the wishlist owner can promote suggestions")

    suggestion = db.query(ItemSuggestion).filter(
        ItemSuggestion.id == suggestion_id,
        ItemSuggestion.wishlist_id == wishlist_id,
    ).first()

    if not suggestion:
        raise HTTPException(status_code=404, detail="Suggestion not found")

    # Create a real item from the suggestion
    new_item = WishlistItem(
        wishlist_id=wishlist_id,
        owner_id=current_user.id,
        title=suggestion.title,
        description=suggestion.description,
        url=suggestion.url,
        image_url=suggestion.image_url,
        price=suggestion.price,
        currency=suggestion.currency or "USD",
        notes=suggestion.notes,
        priority=3,
        quantity=1,
    )
    db.add(new_item)
    db.delete(suggestion)
    db.commit()
    db.refresh(new_item)

    return {"message": "Suggestion promoted to item", "item_id": new_item.id}


@router.post("/{wishlist_id}/guest-shares")
def create_guest_share(
    wishlist_id: int,
    label: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wishlist = db.query(WishList).filter(WishList.id == wishlist_id).first()
    if not wishlist or wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your wishlist")
    token = secrets.token_urlsafe(32)
    share = GuestWishlistShare(
        wishlist_id=wishlist_id,
        token=token,
        label=label.strip() if label else None,
        is_active=True,
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return {
        "id": share.id,
        "token": share.token,
        "label": share.label,
        "created_at": share.created_at,
        "is_active": share.is_active,
        "guest_url": f"/share/{share.token}",
    }


@router.get("/{wishlist_id}/guest-shares")
def list_guest_shares(
    wishlist_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wishlist = db.query(WishList).filter(WishList.id == wishlist_id).first()
    if not wishlist or wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your wishlist")
    shares = db.query(GuestWishlistShare).filter(
        GuestWishlistShare.wishlist_id == wishlist_id,
        GuestWishlistShare.secret_santa_participant_id.is_(None),
    ).order_by(GuestWishlistShare.created_at.desc()).all()
    share_ids = [s.id for s in shares]
    claim_counts: dict = {}
    contribution_counts: dict = {}
    if share_ids:
        # Counts only: never item titles or guest names.
        claim_counts = dict(
            db.query(GuestClaim.share_id, func.count(GuestClaim.id))
            .filter(GuestClaim.share_id.in_(share_ids))
            .group_by(GuestClaim.share_id).all()
        )
        contribution_counts = dict(
            db.query(MoneyContribution.share_id, func.count(MoneyContribution.id))
            .filter(MoneyContribution.share_id.in_(share_ids), MoneyContribution.guest_session_token.isnot(None))
            .group_by(MoneyContribution.share_id).all()
        )
    return [
        {
            "id": s.id,
            "token": s.token,
            "label": s.label,
            "created_at": s.created_at,
            "is_active": s.is_active,
            "guest_url": f"/share/{s.token}",
            "claim_count": claim_counts.get(s.id, 0) + contribution_counts.get(s.id, 0),
        }
        for s in shares
    ]


@router.delete("/{wishlist_id}/guest-shares/{share_id}", status_code=204)
def deactivate_guest_share(
    wishlist_id: int,
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wishlist = db.query(WishList).filter(WishList.id == wishlist_id).first()
    if not wishlist or wishlist.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your wishlist")
    share = db.query(GuestWishlistShare).filter(
        GuestWishlistShare.id == share_id,
        GuestWishlistShare.wishlist_id == wishlist_id,
    ).first()
    if share:
        share.is_active = False
        db.commit()


# ── Collaborator management ────────────────────────────────────────────────────

VALID_PERMISSION_LEVELS = ('viewer', 'editor', 'manager')


def _collaborator_data(share: SharedList) -> dict:
    u = share.user
    return {
        "user_id": u.id,
        "username": u.username,
        "full_name": u.full_name,
        "avatar_url": u.avatar_url,
        "permission_level": share.permission_level,
        "added_at": share.shared_at,
    }


@router.get("/{wishlist_id}/collaborators")
async def list_collaborators(
    wishlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all collaborators on a wishlist. Owner or manager only."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    perm = _get_permission(db, wishlist, current_user.id)
    if perm not in ('owner', 'manager'):
        raise HTTPException(status_code=403, detail="Not authorized")

    shares = (
        db.query(SharedList)
        .filter(SharedList.wishlist_id == wishlist_id)
        .order_by(SharedList.shared_at)
        .all()
    )
    return [_collaborator_data(s) for s in shares]


@router.post("/{wishlist_id}/collaborators")
async def add_collaborator(
    wishlist_id: int,
    username_or_email: str = Form(...),
    permission_level: str = Form('viewer'),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a collaborator by username or email. Owner or manager only."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    perm = _get_permission(db, wishlist, current_user.id)
    if perm not in ('owner', 'manager'):
        raise HTTPException(status_code=403, detail="Not authorized")
    if permission_level not in VALID_PERMISSION_LEVELS:
        raise HTTPException(status_code=422, detail=f"permission_level must be one of {VALID_PERMISSION_LEVELS}")
    # Managers cannot add other managers
    if perm == 'manager' and permission_level == 'manager':
        raise HTTPException(status_code=403, detail="Managers cannot assign the Manager role")

    # Look up target user by username or email (case-insensitive)
    uq = username_or_email.strip().lower()
    target = (
        db.query(User)
        .filter(
            (User.username.ilike(uq)) | (User.email.ilike(uq))
        )
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == wishlist.owner_id:
        raise HTTPException(status_code=400, detail="Cannot add the wishlist owner as a collaborator")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot add yourself as a collaborator")

    existing = _get_share_record(db, wishlist_id, target.id)
    if existing:
        raise HTTPException(status_code=400, detail="User is already a collaborator")

    share = SharedList(
        wishlist_id=wishlist_id,
        user_id=target.id,
        can_edit=(permission_level in ('editor', 'manager')),
        permission_level=permission_level,
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return _collaborator_data(share)


@router.put("/{wishlist_id}/collaborators/{collab_user_id}")
async def update_collaborator(
    wishlist_id: int,
    collab_user_id: int,
    permission_level: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a collaborator's permission level. Owner or manager only."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    perm = _get_permission(db, wishlist, current_user.id)
    if perm not in ('owner', 'manager'):
        raise HTTPException(status_code=403, detail="Not authorized")
    if permission_level not in VALID_PERMISSION_LEVELS:
        raise HTTPException(status_code=422, detail=f"permission_level must be one of {VALID_PERMISSION_LEVELS}")
    if perm == 'manager' and permission_level == 'manager':
        raise HTTPException(status_code=403, detail="Managers cannot assign the Manager role")

    share = _get_share_record(db, wishlist_id, collab_user_id)
    if not share:
        raise HTTPException(status_code=404, detail="Collaborator not found")
    # Managers cannot modify other managers
    if perm == 'manager' and share.permission_level == 'manager':
        raise HTTPException(status_code=403, detail="Managers cannot modify other managers")

    share.permission_level = permission_level
    share.can_edit = permission_level in ('editor', 'manager')
    db.commit()
    return {"message": "Permission updated", "permission_level": permission_level}


@router.delete("/{wishlist_id}/collaborators/{collab_user_id}")
async def remove_collaborator(
    wishlist_id: int,
    collab_user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a collaborator. Owner can remove anyone; managers can remove viewer/editor only."""
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    perm = _get_permission(db, wishlist, current_user.id)
    if perm not in ('owner', 'manager'):
        raise HTTPException(status_code=403, detail="Not authorized")

    share = _get_share_record(db, wishlist_id, collab_user_id)
    if not share:
        raise HTTPException(status_code=404, detail="Collaborator not found")
    if perm == 'manager' and share.permission_level == 'manager':
        raise HTTPException(status_code=403, detail="Managers cannot remove other managers")

    db.delete(share)
    db.commit()
    return {"message": "Collaborator removed"}

