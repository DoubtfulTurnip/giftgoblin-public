from datetime import datetime, timedelta, timezone

from app.core.reservations import RESERVATION_DAYS, due_for_warning, expire_reservations
from app.models.wishlist import GuestClaim, GuestWishlistShare, Item, ItemReservation, SharedList

from .conftest import auth_headers, create_user, create_wishlist


def _setup(db):
    owner = create_user(db, "o@example.com", "owner")
    buyer = create_user(db, "b@example.com", "buyer")
    wl = create_wishlist(db, owner.id)
    db.add(SharedList(wishlist_id=wl.id, user_id=buyer.id, can_edit=False, permission_level="viewer"))
    item = Item(title="Lego", wishlist_id=wl.id, owner_id=owner.id, quantity=1)
    db.add(item)
    db.commit()
    db.refresh(item)
    return owner, buyer, wl, item


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def test_reserving_sets_a_seven_day_expiry_and_says_so(client, db_session):
    _, buyer, wl, item = _setup(db_session)

    res = client.post(f"/api/items/{item.id}/reserve", headers=auth_headers(buyer), data={"quantity": 1})
    assert res.status_code == 200
    body = res.json()
    assert body["reservation_days"] == RESERVATION_DAYS == 7
    expires = _aware(datetime.fromisoformat(body["expires_at"]))
    assert timedelta(days=6, hours=23) < expires - datetime.now(timezone.utc) <= timedelta(days=7)

    seen = client.get(f"/api/lists/{wl.id}", headers=auth_headers(buyer)).json()["items"][0]
    assert seen["my_reservation_expires_at"] == body["expires_at"]


def test_expired_reservations_are_removed_and_item_is_available_again(db_session):
    _, buyer, _, item = _setup(db_session)
    now = datetime.now(timezone.utc)
    db_session.add(ItemReservation(item_id=item.id, user_id=buyer.id, quantity=1, expires_at=now - timedelta(minutes=1)))
    db_session.commit()

    assert expire_reservations(db_session, now) == 1
    assert db_session.query(ItemReservation).count() == 0


def test_live_reservations_survive_the_sweep(db_session):
    _, buyer, _, item = _setup(db_session)
    now = datetime.now(timezone.utc)
    db_session.add(ItemReservation(item_id=item.id, user_id=buyer.id, quantity=1, expires_at=now + timedelta(days=3)))
    db_session.commit()

    assert expire_reservations(db_session, now) == 0
    assert db_session.query(ItemReservation).count() == 1


def test_expired_guest_reservations_go_but_guest_purchases_stay(db_session):
    owner, _, wl, item = _setup(db_session)
    other = Item(title="Book", wishlist_id=wl.id, owner_id=owner.id, quantity=1)
    db_session.add(other)
    share = GuestWishlistShare(wishlist_id=wl.id, token="t")
    db_session.add(share)
    db_session.commit()
    now = datetime.now(timezone.utc)
    db_session.add_all([
        GuestClaim(share_id=share.id, item_id=item.id, claim_type="reserve", guest_session_token="a", quantity=1, expires_at=now - timedelta(hours=1)),
        GuestClaim(share_id=share.id, item_id=other.id, claim_type="purchase", guest_session_token="a", quantity=1),
    ])
    db_session.commit()

    assert expire_reservations(db_session, now) == 1
    assert [c.claim_type for c in db_session.query(GuestClaim).all()] == ["purchase"]


def test_warning_window_is_the_last_24_hours_and_only_unwarned(db_session):
    owner, buyer, wl, item = _setup(db_session)
    second = Item(title="Book", wishlist_id=wl.id, owner_id=owner.id, quantity=1)
    third = Item(title="Game", wishlist_id=wl.id, owner_id=owner.id, quantity=1)
    db_session.add_all([second, third])
    db_session.commit()
    now = datetime.now(timezone.utc)
    db_session.add_all([
        ItemReservation(item_id=item.id, user_id=buyer.id, quantity=1, expires_at=now + timedelta(hours=20)),
        ItemReservation(item_id=second.id, user_id=buyer.id, quantity=1, expires_at=now + timedelta(days=3)),
        ItemReservation(item_id=third.id, user_id=buyer.id, quantity=1, expires_at=now + timedelta(hours=10), expiry_warning_sent_at=now),
    ])
    db_session.commit()

    due = due_for_warning(db_session, now)
    assert [r.item_id for r in due] == [item.id]


def test_guest_reserve_sets_expiry_and_purchase_clears_it(client, db_session):
    owner, _, wl, item = _setup(db_session)
    share = GuestWishlistShare(wishlist_id=wl.id, token="gt")
    db_session.add(share)
    db_session.commit()

    def claim(kind):
        return client.post(
            f"/api/guest/gt/items/{item.id}/claim",
            data={"claim_type": kind, "guest_session_token": "sess", "guest_name": "Pat", "quantity": 1},
        ).json()

    reserved = claim("reserve")
    assert reserved["my_claim"]["expires_at"] is not None
    bought = claim("purchase")
    assert bought["my_claim"]["expires_at"] is None
