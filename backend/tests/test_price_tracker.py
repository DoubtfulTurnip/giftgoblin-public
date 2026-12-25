from datetime import datetime, timedelta, timezone

from app.core.price_tracker import (
    downsample,
    is_recent_drop,
    lowest_flags,
    summarise_history,
)
from app.models.wishlist import Item, ItemWatch, PriceHistory, SharedList

from .conftest import auth_headers, create_user, create_wishlist

NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)


def _rows(*pairs):
    return [(price, NOW - timedelta(days=days_ago)) for price, days_ago in pairs]


def test_summary_of_empty_history():
    summary = summarise_history([], NOW)
    assert summary["check_count"] == 0
    assert summary["sparkline"] == []
    assert lowest_flags(10.0, summary) == (False, False)


def test_summary_tracks_lowest_and_last_change():
    summary = summarise_history(_rows((100, 30), (80, 20), (80, 10), (90, 2), (90, 0)), NOW)
    assert summary["lowest_price"] == 80
    assert summary["highest_price"] == 100
    assert summary["last_change_pct"] == 12.5
    assert summary["last_change_at"] == NOW - timedelta(days=2)
    assert summary["change_since_first_pct"] == -10.0


def test_lowest_lands_on_first_occurrence():
    summary = summarise_history(_rows((80, 30), (100, 20), (80, 5)), NOW)
    assert summary["lowest_at"] == NOW - timedelta(days=30)


def test_flat_history_has_no_change_and_no_lowest_flags():
    summary = summarise_history(_rows((50, 10), (50, 5), (50, 0)), NOW)
    assert summary["last_change_pct"] is None
    assert lowest_flags(50, summary) == (False, False)


def test_recent_drop_only_within_a_week():
    recent = summarise_history(_rows((100, 20), (90, 3)), NOW)
    old = summarise_history(_rows((100, 40), (90, 20)), NOW)
    rise = summarise_history(_rows((90, 20), (100, 3)), NOW)
    assert is_recent_drop(recent, NOW)
    assert not is_recent_drop(old, NOW)
    assert not is_recent_drop(rise, NOW)


def test_near_lowest_allows_five_percent():
    summary = summarise_history(_rows((100, 20), (80, 10), (83, 0)), NOW)
    assert lowest_flags(83, summary) == (False, True)
    assert lowest_flags(80, summary) == (True, True)
    assert lowest_flags(90, summary) == (False, False)


def test_downsample_keeps_ends_and_caps_length():
    points = [(float(i), NOW + timedelta(hours=i)) for i in range(200)]
    thinned = downsample(points, 30)
    assert len(thinned) <= 31
    assert thinned[0] == points[0]
    assert thinned[-1] == points[-1]
    assert downsample(points[:10], 30) == points[:10]


def test_naive_timestamps_are_treated_as_utc():
    naive = [(10.0, datetime(2026, 10, 1)), (8.0, datetime(2026, 10, 20))]
    summary = summarise_history(naive, NOW)
    assert summary["last_change_pct"] == -20.0


def _item(db, wishlist, owner, title="Kettle", price=50.0, url="https://example.com/kettle"):
    item = Item(
        title=title, url=url, price=price, currency="GBP",
        wishlist_id=wishlist.id, owner_id=owner.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _history(db, item, *pairs):
    for price, days_ago in pairs:
        db.add(PriceHistory(item_id=item.id, price=price, recorded_at=datetime.now(timezone.utc) - timedelta(days=days_ago)))
    db.commit()


def test_watched_endpoint_empty(client, db_session):
    user = create_user(db_session, "a@example.com", "a")
    response = client.get("/api/items/watched", headers=auth_headers(user))
    assert response.status_code == 200
    assert response.json() == {"summary": {"watching": 0, "drops_this_week": 0, "near_lowest": 0}, "items": []}


def test_watched_endpoint_returns_stats_for_shared_item(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    viewer = create_user(db_session, "viewer@example.com", "viewer")
    wishlist = create_wishlist(db_session, owner.id, "Birthday")
    db_session.add(SharedList(wishlist_id=wishlist.id, user_id=viewer.id))
    item = _item(db_session, wishlist, owner, price=80.0)
    _history(db_session, item, (100.0, 20), (90.0, 10), (80.0, 2))
    db_session.add(ItemWatch(item_id=item.id, user_id=viewer.id, target_price=75.0))
    db_session.commit()

    response = client.get("/api/items/watched", headers=auth_headers(viewer))
    assert response.status_code == 200
    body = response.json()
    assert body["summary"] == {"watching": 1, "drops_this_week": 1, "near_lowest": 1}
    row = body["items"][0]
    assert row["title"] == "Kettle"
    assert row["wishlist_name"] == "Birthday"
    assert row["owner_name"] == "owner"
    assert row["is_owner"] is False
    assert row["lowest_price"] == 80.0
    assert row["target_price"] == 75.0
    assert row["target_reached"] is False
    assert row["recent_drop"] is True
    assert row["is_lowest"] is True
    assert row["last_change_pct"] < 0
    assert len(row["sparkline"]) == 3


def test_watched_endpoint_hides_items_the_user_can_no_longer_see(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    viewer = create_user(db_session, "viewer@example.com", "viewer")
    wishlist = create_wishlist(db_session, owner.id)
    item = _item(db_session, wishlist, owner)
    db_session.add(ItemWatch(item_id=item.id, user_id=viewer.id))
    db_session.commit()

    response = client.get("/api/items/watched", headers=auth_headers(viewer))
    assert response.json()["items"] == []


def test_watched_endpoint_only_returns_own_watches(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    other = create_user(db_session, "other@example.com", "other")
    wishlist = create_wishlist(db_session, owner.id)
    item = _item(db_session, wishlist, owner)
    db_session.add(ItemWatch(item_id=item.id, user_id=owner.id))
    db_session.commit()

    assert client.get("/api/items/watched", headers=auth_headers(other)).json()["items"] == []
    assert len(client.get("/api/items/watched", headers=auth_headers(owner)).json()["items"]) == 1


def test_set_and_clear_target_price(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    wishlist = create_wishlist(db_session, owner.id)
    item = _item(db_session, wishlist, owner)
    db_session.add(ItemWatch(item_id=item.id, user_id=owner.id))
    db_session.commit()
    headers = auth_headers(owner)

    response = client.patch(f"/api/items/{item.id}/watch", headers=headers, json={"target_price": 42.5})
    assert response.status_code == 200
    assert response.json()["target_price"] == 42.5

    response = client.patch(f"/api/items/{item.id}/watch", headers=headers, json={"target_price": None})
    assert response.status_code == 200
    assert response.json()["target_price"] is None


def test_target_price_must_be_positive(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    wishlist = create_wishlist(db_session, owner.id)
    item = _item(db_session, wishlist, owner)
    db_session.add(ItemWatch(item_id=item.id, user_id=owner.id))
    db_session.commit()

    response = client.patch(f"/api/items/{item.id}/watch", headers=auth_headers(owner), json={"target_price": -3})
    assert response.status_code == 422


def test_target_price_requires_an_existing_watch(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    wishlist = create_wishlist(db_session, owner.id)
    item = _item(db_session, wishlist, owner)

    response = client.patch(f"/api/items/{item.id}/watch", headers=auth_headers(owner), json={"target_price": 10})
    assert response.status_code == 404
