from sqlalchemy.orm import Session
from app.models.group import GroupMember


def shares_group(db: Session, user_a_id: int, user_b_id: int) -> bool:
    """Return True if user_a and user_b share at least one group."""
    if user_a_id == user_b_id:
        return True
    owner_groups = db.query(GroupMember.group_id).filter(
        GroupMember.user_id == user_a_id
    ).subquery()
    return db.query(GroupMember).filter(
        GroupMember.group_id.in_(owner_groups),
        GroupMember.user_id == user_b_id
    ).first() is not None


def wishlists_visible_to(db: Session, owner_id: int, viewer_id: int) -> list:
    """Wishlists owned by owner_id that viewer_id is allowed to open, in name order."""
    from app.models.wishlist import SharedList, WishList

    query = db.query(WishList).filter(WishList.owner_id == owner_id)
    if owner_id != viewer_id:
        shared_ids = [
            row[0]
            for row in db.query(SharedList.wishlist_id).filter(SharedList.user_id == viewer_id).all()
        ]
        in_group = shares_group(db, owner_id, viewer_id)
        visible = WishList.id.in_(shared_ids) if shared_ids else WishList.id == -1
        if in_group:
            visible = visible | (WishList.is_public == True)  # noqa: E712
        query = query.filter(visible)
    return query.order_by(WishList.name, WishList.id).all()
