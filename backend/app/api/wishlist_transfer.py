"""Portable wishlist documents. Only explicitly listed gift details leave the list."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.api.lists import _get_permission
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.validators import validate_safe_url
from app.models.user import User
from app.models.wishlist import Item, WishList

router = APIRouter()


class Gift(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True, allow_inf_nan=False)
    title: str = Field(min_length=1, max_length=500)
    description: str | None = Field(None, max_length=10000)
    item_type: Literal["regular", "voucher", "money_goal"] = "regular"
    url: str | None = Field(None, max_length=4096)
    image_url: str | None = Field(None, max_length=4096)
    price: float | None = Field(None, ge=0)
    currency: str | None = Field(None, pattern=r"^[A-Za-z]{3}$")
    priority: int = Field(3, ge=1, le=4)
    quantity: int = Field(1, ge=1, le=1000000)
    goal_amount: float | None = Field(None, gt=0)
    cap_at_goal: bool = False
    hide_goal_progress: bool = True
    contribution_end_date: datetime | None = None

    @field_validator("url", "image_url")
    @classmethod
    def check_url(cls, value):
        return validate_safe_url(value) if value else None

    @model_validator(mode="after")
    def check_goal(self):
        if self.item_type == "money_goal" and self.goal_amount is None:
            raise ValueError("A money goal needs a target amount")
        return self


class WishlistDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(None, max_length=10000)
    icon: str = Field("📋", max_length=10)
    items: list[Gift] = Field(max_length=2000)


@router.get("/{wishlist_id}/export", response_model=WishlistDocument)
def export_list(wishlist_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wishlist = db.get(WishList, wishlist_id)
    if wishlist is None or _get_permission(db, wishlist, user.id) not in ("owner", "manager"):
        raise HTTPException(404, "Wishlist unavailable")
    return WishlistDocument(version=1, name=wishlist.name, description=wishlist.description,
                            icon=wishlist.icon, items=[Gift.model_validate(item) for item in wishlist.items])


@router.post("/import", status_code=201)
def import_list(document: WishlistDocument, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    with db.begin_nested():
        wishlist = WishList(name=document.name, description=document.description, icon=document.icon,
                            owner_id=user.id, is_public=False)
        db.add(wishlist)
        db.flush()
        db.add_all(Item(wishlist_id=wishlist.id, owner_id=user.id, **gift.model_dump()) for gift in document.items)
    db.commit()
    return {"id": wishlist.id}
