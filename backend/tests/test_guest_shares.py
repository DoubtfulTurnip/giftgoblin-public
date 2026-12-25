"""Owner view of guest wishlist links: claim counts, hidden Secret Santa shares, unchanged guest API."""
from app.models.wishlist import GuestClaim, GuestWishlistShare, Item, MoneyContribution
from tests.conftest import auth_headers, create_user, create_wishlist


def make_item(db, wishlist, title="Lamp", **kw):
    item = Item(wishlist_id=wishlist.id, owner_id=wishlist.owner_id, title=title, quantity=kw.pop("quantity", 5), **kw)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def make_share(db, wishlist, token, label=None, **kw):
    share = GuestWishlistShare(wishlist_id=wishlist.id, token=token, label=label, **kw)
    db.add(share)
    db.commit()
    db.refresh(share)
    return share


def add_claim(db, share, item, session, claim_type="reserve"):
    db.add(GuestClaim(
        share_id=share.id, item_id=item.id, claim_type=claim_type,
        guest_name="Nan", guest_session_token=session, quantity=1,
    ))
    db.commit()


def test_claim_count_equals_claims_on_that_share(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = make_item(db_session, wl)
    other_item = make_item(db_session, wl, title="Mug")
    busy = make_share(db_session, wl, "busy-token", label="Nan's side")
    quiet = make_share(db_session, wl, "quiet-token")
    add_claim(db_session, busy, item, "s1")
    add_claim(db_session, busy, other_item, "s1", "purchase")
    add_claim(db_session, busy, item, "s2")
    r = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(owner))
    assert r.status_code == 200
    counts = {s["token"]: s["claim_count"] for s in r.json()}
    assert counts == {"busy-token": 3, "quiet-token": 0}
    assert quiet.id


def test_claim_count_includes_guest_money_contributions_for_that_share_only(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    goal = make_item(db_session, wl, title="Trip", item_type="money_goal", goal_amount=100.0)
    a = make_share(db_session, wl, "a-token")
    b = make_share(db_session, wl, "b-token")
    db_session.add_all([
        MoneyContribution(item_id=goal.id, guest_session_token="s1", amount=5.0, share_id=a.id),
        MoneyContribution(item_id=goal.id, guest_session_token="s2", amount=5.0, share_id=a.id),
        MoneyContribution(item_id=goal.id, guest_session_token="s3", amount=5.0, share_id=b.id),
        # A signed-in contributor is not a guest and must not count.
        MoneyContribution(item_id=goal.id, user_id=owner.id, amount=5.0),
    ])
    db_session.commit()
    r = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(owner))
    counts = {s["token"]: s["claim_count"] for s in r.json()}
    assert counts == {"a-token": 2, "b-token": 1}


def test_contribute_endpoint_records_the_share(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    goal = make_item(db_session, wl, title="Trip", item_type="money_goal", goal_amount=100.0)
    make_share(db_session, wl, "c-token")
    r = client.post(
        f"/api/guest/c-token/items/{goal.id}/contribute",
        data={"amount": "10", "guest_session_token": "sess-1"},
    )
    assert r.status_code == 200
    listing = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(owner)).json()
    assert listing[0]["claim_count"] == 1


def test_claim_count_never_exposes_names_or_items(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = make_item(db_session, wl, title="Secret lamp")
    share = make_share(db_session, wl, "x-token")
    add_claim(db_session, share, item, "s1")
    body = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(owner)).text
    assert "Secret lamp" not in body and "Nan" not in body and "s1" not in body


def test_secret_santa_share_is_hidden_and_normal_share_listed(client, db_session):
    from tests.santa_helpers import make_event, make_group

    owner = create_user(db_session, "o@example.com", "owner")
    friend = create_user(db_session, "f@example.com", "friend")
    group = make_group(db_session, owner, [friend])
    event = make_event(db_session, group, owner)
    participant = event.participants[0]
    wl = create_wishlist(db_session, owner.id)
    make_share(db_session, wl, "santa-token", secret_santa_participant_id=participant.id)
    make_share(db_session, wl, "normal-token", label="Family")
    r = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(owner))
    tokens = [s["token"] for s in r.json()]
    assert tokens == ["normal-token"]


def test_non_owner_gets_403(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    stranger = create_user(db_session, "s@example.com", "stranger")
    wl = create_wishlist(db_session, owner.id)
    r = client.get(f"/api/lists/{wl.id}/guest-shares", headers=auth_headers(stranger))
    assert r.status_code == 403


def test_guest_wishlist_response_shape_is_unchanged(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = make_item(db_session, wl)
    share = make_share(db_session, wl, "shape-token", label="Family")
    add_claim(db_session, share, item, "mine")
    data = client.get("/api/guest/shape-token?session=mine").json()
    assert set(data) == {"id", "name", "description", "owner", "share_label", "items"}
    assert set(data["items"][0]) == {
        "id", "title", "description", "url", "image_url", "price", "currency", "priority",
        "quantity", "quantity_available", "is_fully_claimed", "my_claim", "other_claims",
        "purchase_count", "item_type", "goal_amount", "hide_goal_progress",
        "contribution_end_date", "cap_at_goal", "contributions_total", "contributions_count",
        "my_contribution_amount",
    }
    assert set(data["items"][0]["my_claim"]) == {"claim_type", "quantity", "guest_name", "expires_at"}


def test_my_contributions_lists_only_this_sessions_contributions(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    goal = make_item(db_session, wl, title="Trip", item_type="money_goal", goal_amount=100.0)
    share = make_share(db_session, wl, "m-token")
    db_session.add_all([
        MoneyContribution(item_id=goal.id, guest_session_token="mine", amount=7.5, share_id=share.id),
        MoneyContribution(item_id=goal.id, guest_session_token="theirs", amount=9.0, share_id=share.id),
    ])
    db_session.commit()
    rows = client.get("/api/guest/m-token/my-contributions?session=mine").json()
    assert [(r["item_id"], r["amount"]) for r in rows] == [(goal.id, 7.5)]
    assert set(rows[0]) == {"id", "item_id", "amount"}
    assert client.get("/api/guest/nope/my-contributions?session=mine").status_code == 404
