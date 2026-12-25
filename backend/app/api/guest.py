"""Guest wishlist access — no authentication required."""
import secrets
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Form, Query, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.reservations import iso as iso_dt, new_expiry
from app.models.wishlist import WishList, Item, GuestWishlistShare, GuestClaim, ItemReservation, MoneyContribution, Purchase

router = APIRouter()


def _get_active_share(db: Session, token: str) -> GuestWishlistShare:
    share = db.query(GuestWishlistShare).filter(
        GuestWishlistShare.token == token,
        GuestWishlistShare.is_active == True,
    ).first()
    if not share:
        raise HTTPException(status_code=404, detail="This sharing link is no longer active or does not exist.")
    return share


def _item_claim_summary(item: Item, share_id: int, session_token: Optional[str], is_owner: bool, db: Session):
    """Compute claim totals for an item, including guest claims."""
    auth_reserved = sum(r.quantity for r in item.reservations)
    auth_purchased = sum(p.quantity for p in item.purchases)

    # Count ALL guest claims across ALL share links for capacity purposes,
    # so claims via one public link correctly block capacity on another.
    guest_reserved = sum(c.quantity for c in item.guest_claims if c.claim_type == "reserve")
    guest_purchased = sum(c.quantity for c in item.guest_claims if c.claim_type == "purchase")

    total_reserved = auth_reserved + guest_reserved
    total_purchased = auth_purchased + guest_purchased
    qty = item.quantity or 1
    quantity_available = max(0, qty - total_reserved - total_purchased)
    is_voucher = item.item_type == 'voucher'
    
    my_claim = None
    if session_token:
        my_claim = next(
            (c for c in item.guest_claims if c.guest_session_token == session_token),
            None
        )
    
    # Other guest names on this item (for this share)
    other_claims = [
        {
            "claim_type": c.claim_type,
            "guest_name": c.guest_name or "Anonymous",
            "quantity": c.quantity,
        }
        for c in item.guest_claims
        if c.share_id == share_id and (not session_token or c.guest_session_token != session_token)
    ]
    
    contributions_total = sum(c.amount for c in item.money_contributions)
    contributions_count = len(item.money_contributions)
    my_contribution_amount = sum(
        c.amount for c in item.money_contributions
        if session_token and c.guest_session_token == session_token
    )

    return {
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "url": item.url,
        "image_url": item.image_url,
        "price": item.price,
        "currency": item.currency,
        "priority": item.priority,
        "quantity": qty,
        "quantity_available": quantity_available,
        "is_fully_claimed": (quantity_available <= 0 or item.bought_marked_at is not None) and not is_voucher,
        "my_claim": {
            "claim_type": my_claim.claim_type,
            "quantity": my_claim.quantity,
            "guest_name": my_claim.guest_name,
            "expires_at": iso_dt(my_claim.expires_at) if my_claim.claim_type == "reserve" else None,
        } if my_claim else None,
        "other_claims": other_claims,
        "purchase_count": (auth_purchased + guest_purchased) if is_voucher else None,
        "item_type": item.item_type or 'regular',
        "goal_amount": item.goal_amount,
        "hide_goal_progress": item.hide_goal_progress if item.hide_goal_progress is not None else True,
        "contribution_end_date": item.contribution_end_date.isoformat() if item.contribution_end_date else None,
        "cap_at_goal": item.cap_at_goal if item.cap_at_goal is not None else False,
        # Guests are contributors — they always see progress regardless of hide_goal_progress
        "contributions_total": contributions_total,
        "contributions_count": contributions_count,
        "my_contribution_amount": my_contribution_amount,
    }


@router.get("/guest/{token}")
def get_guest_wishlist(
    token: str,
    session: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    share = _get_active_share(db, token)
    wishlist = db.query(WishList).filter(WishList.id == share.wishlist_id).first()
    if not wishlist:
        raise HTTPException(status_code=404, detail="Wishlist not found.")
    
    # Show all items
    items_data = [
        _item_claim_summary(item, share.id, session, False, db)
        for item in wishlist.items
    ]
    
    return {
        "id": wishlist.id,
        "name": wishlist.name,
        "description": wishlist.description,
        "owner": wishlist.owner.username if wishlist.owner else None,
        "share_label": share.label,
        "items": items_data,
    }


@router.post("/guest/{token}/items/{item_id}/claim")
def guest_claim_item(
    token: str,
    item_id: int,
    request: Request,
    claim_type: str = Form(...),
    guest_session_token: str = Form(...),
    guest_name: Optional[str] = Form(None),
    quantity: int = Form(1),
    db: Session = Depends(get_db),
):
    if claim_type not in ("reserve", "purchase"):
        raise HTTPException(status_code=422, detail="claim_type must be 'reserve' or 'purchase'")
    if quantity < 1:
        raise HTTPException(status_code=422, detail="Quantity must be at least 1")
    
    share = _get_active_share(db, token)
    
    item = db.query(Item).filter(Item.id == item_id, Item.wishlist_id == share.wishlist_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found on this wishlist.")

    if item.bought_marked_at is not None and item.item_type != 'voucher':
        raise HTTPException(status_code=400, detail="This item has already been marked as bought")

    if item.item_type == 'voucher':
        if claim_type == 'reserve':
            raise HTTPException(status_code=400, detail="Vouchers can be bought directly at any time and don't need to be reserved")
    else:
        # Compute available quantity excluding this session's existing claim
        auth_reserved = sum(r.quantity for r in item.reservations)
        auth_purchased = sum(p.quantity for p in item.purchases)
        guest_reserved = sum(
            c.quantity for c in item.guest_claims
            if c.claim_type == "reserve" and c.guest_session_token != guest_session_token
        )
        guest_purchased = sum(
            c.quantity for c in item.guest_claims
            if c.claim_type == "purchase" and c.guest_session_token != guest_session_token
        )
        total_claimed_by_others = auth_reserved + auth_purchased + guest_reserved + guest_purchased
        available_for_this_session = (item.quantity or 1) - total_claimed_by_others

        if quantity > available_for_this_session:
            raise HTTPException(
                status_code=422,
                detail=f"Only {available_for_this_session} available. Cannot claim {quantity}."
            )
    
    # Capture request metadata for audit purposes
    ip = request.client.host if request.client else None
    ua = (request.headers.get("user-agent") or "")[:512] or None

    # Upsert
    existing = db.query(GuestClaim).filter(
        GuestClaim.item_id == item_id,
        GuestClaim.guest_session_token == guest_session_token,
    ).first()

    if existing:
        if claim_type == "reserve" and (existing.claim_type != "reserve" or existing.expires_at is None):
            existing.expires_at = new_expiry()
        elif claim_type != "reserve":
            existing.expires_at = None
        existing.claim_type = claim_type
        existing.guest_name = guest_name.strip() if guest_name else None
        existing.quantity = quantity
        existing.ip_address = ip
        existing.user_agent = ua
    else:
        claim = GuestClaim(
            share_id=share.id,
            item_id=item_id,
            claim_type=claim_type,
            guest_name=guest_name.strip() if guest_name else None,
            guest_session_token=guest_session_token,
            quantity=quantity,
            ip_address=ip,
            user_agent=ua,
            expires_at=new_expiry() if claim_type == "reserve" else None,
        )
        db.add(claim)
    
    db.commit()
    db.refresh(item)
    
    return _item_claim_summary(item, share.id, guest_session_token, False, db)


@router.delete("/guest/{token}/items/{item_id}/claim", status_code=204)
def guest_unclaim_item(
    token: str,
    item_id: int,
    guest_session_token: str = Form(...),
    db: Session = Depends(get_db),
):
    share = _get_active_share(db, token)
    
    claim = db.query(GuestClaim).filter(
        GuestClaim.item_id == item_id,
        GuestClaim.guest_session_token == guest_session_token,
        GuestClaim.share_id == share.id,
    ).first()
    
    if claim:
        db.delete(claim)
        db.commit()


@router.post("/guest/{token}/confirm-link")
def confirm_management_link(
    token: str,
    guest_session_token: str = Form(...),
    db: Session = Depends(get_db),
):
    """Mark that a guest has saved their personal management link.
    Updates all claims for this session with a timestamp so admins can see the guest
    has acknowledged how to return and manage their claims.
    """
    share = _get_active_share(db, token)
    now = datetime.now(timezone.utc)
    claims = db.query(GuestClaim).filter(
        GuestClaim.guest_session_token == guest_session_token,
        GuestClaim.share_id == share.id,
    ).all()
    for c in claims:
        c.management_link_saved_at = now
    db.commit()
    return {"message": "Confirmed", "count": len(claims)}


@router.post("/guest/{token}/items/{item_id}/contribute")
def guest_contribute(
    token: str,
    item_id: int,
    amount: float = Form(...),
    message: Optional[str] = Form(None, max_length=200),
    is_anonymous: bool = Form(False),
    guest_session_token: str = Form(...),
    guest_name: Optional[str] = Form(None, max_length=100),
    db: Session = Depends(get_db),
):
    """Contribute an amount toward a money goal item as a guest."""
    from datetime import datetime, timezone as tz
    share = _get_active_share(db, token)
    item = db.query(Item).filter(Item.id == item_id, Item.wishlist_id == share.wishlist_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if (item.item_type or 'regular') != 'money_goal':
        raise HTTPException(status_code=400, detail="Item is not a money goal")
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")
    if item.bought_marked_at is not None:
        raise HTTPException(status_code=400, detail="This item has already been marked as bought")

    # Block if contribution end date has passed
    if item.contribution_end_date and datetime.now(tz.utc) >= item.contribution_end_date:
        raise HTTPException(status_code=400, detail="Contributions for this item have closed.")

    # Block if cap_at_goal is enabled and goal is met or would be exceeded
    if item.cap_at_goal and item.goal_amount:
        current_total = sum(c.amount for c in item.money_contributions)
        if current_total >= item.goal_amount:
            raise HTTPException(status_code=400, detail="This goal has already been fully funded.")
        if current_total + amount > item.goal_amount:
            remaining = item.goal_amount - current_total
            raise HTTPException(status_code=400, detail=f"Maximum contribution is {remaining:.2f} (would exceed goal).")

    contribution = MoneyContribution(
        item_id=item_id,
        user_id=None,
        guest_session_token=guest_session_token,
        guest_name=guest_name,
        share_id=share.id,
        amount=amount,
        message=message,
        is_anonymous=is_anonymous,
    )
    db.add(contribution)
    db.commit()
    db.refresh(item)

    contributions_total = sum(c.amount for c in item.money_contributions)
    return {
        "message": "Contribution added",
        "contribution_id": contribution.id,
        "contributions_total": contributions_total,
        "contributions_count": len(item.money_contributions),
    }


@router.get("/guest/{token}/my-contributions")
def guest_my_contributions(
    token: str,
    session: str = Query(...),
    db: Session = Depends(get_db),
):
    """The money contributions made with this personal link, so a guest can review and undo them."""
    share = _get_active_share(db, token)
    rows = (
        db.query(MoneyContribution)
        .join(Item, Item.id == MoneyContribution.item_id)
        .filter(Item.wishlist_id == share.wishlist_id, MoneyContribution.guest_session_token == session)
        .order_by(MoneyContribution.id)
        .all()
    )
    return [{"id": c.id, "item_id": c.item_id, "amount": c.amount} for c in rows]


@router.delete("/guest/{token}/contributions/{contribution_id}", status_code=200)
def guest_remove_contribution(
    token: str,
    contribution_id: int,
    guest_session_token: str = Form(...),
    db: Session = Depends(get_db),
):
    """Remove a guest contribution (only if session token matches)."""
    share = _get_active_share(db, token)
    contribution = db.query(MoneyContribution).filter(
        MoneyContribution.id == contribution_id,
    ).first()
    if not contribution:
        raise HTTPException(status_code=404, detail="Contribution not found")

    # Verify the item belongs to this share's wishlist
    item = db.query(Item).filter(Item.id == contribution.item_id, Item.wishlist_id == share.wishlist_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Contribution not found")

    if contribution.guest_session_token != guest_session_token:
        raise HTTPException(status_code=403, detail="Not authorised to remove this contribution")

    db.delete(contribution)
    db.commit()
    db.refresh(item)

    contributions_total = sum(c.amount for c in item.money_contributions)
    return {
        "message": "Contribution removed",
        "contributions_total": contributions_total,
        "contributions_count": len(item.money_contributions),
    }
