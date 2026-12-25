from app.models.wishlist import Item, Purchase, SharedList

from .conftest import auth_headers, create_user, create_wishlist


def _item(db, wishlist, owner_id, **kw):
    item = Item(title="Lego set", wishlist_id=wishlist.id, owner_id=owner_id, quantity=kw.pop("quantity", 1), **kw)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _share(db, wishlist, user, level):
    db.add(SharedList(wishlist_id=wishlist.id, user_id=user.id, can_edit=level != "viewer", permission_level=level))
    db.commit()


def _mark(client, user, item, **data):
    payload = {"bought_by_name": "Aunt May"}
    payload.update(data)
    return client.post(f"/api/items/{item.id}/mark-bought", headers=auth_headers(user), data=payload)


def test_owner_can_mark_and_see_details(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)

    res = _mark(client, owner, item, bought_by_email="may@example.com")
    assert res.status_code == 200
    assert res.json()["bought_by_name"] == "Aunt May"

    detail = client.get(f"/api/lists/{wl.id}", headers=auth_headers(owner)).json()["items"][0]
    assert detail["marked_bought"] is True
    assert detail["bought_by_name"] == "Aunt May"
    assert detail["bought_by_email"] == "may@example.com"


def test_co_owner_editor_and_manager_can_mark(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    editor = create_user(db_session, "e@example.com", "editor")
    manager = create_user(db_session, "m@example.com", "manager")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, editor, "editor")
    _share(db_session, wl, manager, "manager")
    one = _item(db_session, wl, owner.id)
    two = _item(db_session, wl, owner.id)

    assert _mark(client, editor, one).status_code == 200
    assert _mark(client, manager, two).status_code == 200


def test_viewer_and_stranger_cannot_mark(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    viewer = create_user(db_session, "v@example.com", "viewer")
    stranger = create_user(db_session, "s@example.com", "stranger")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, viewer, "viewer")
    item = _item(db_session, wl, owner.id)

    assert _mark(client, viewer, item).status_code == 403
    assert _mark(client, stranger, item).status_code == 403
    assert client.delete(f"/api/items/{item.id}/mark-bought", headers=auth_headers(viewer)).status_code == 403


def test_name_required_and_email_validated(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)

    assert _mark(client, owner, item, bought_by_name="   ").status_code == 422
    assert _mark(client, owner, item, bought_by_email="not-an-email").status_code == 422
    assert _mark(client, owner, item, bought_by_email="").status_code == 200


def test_viewer_sees_item_as_bought_without_details(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    viewer = create_user(db_session, "v@example.com", "viewer")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, viewer, "viewer")
    item = _item(db_session, wl, owner.id)
    _mark(client, owner, item, bought_by_email="may@example.com")

    seen = client.get(f"/api/lists/{wl.id}", headers=auth_headers(viewer)).json()["items"][0]
    assert seen["is_purchased"] is True
    assert seen["is_fully_claimed"] is True
    assert "bought_by_name" not in seen
    assert "bought_by_email" not in seen

    res = client.post(f"/api/items/{item.id}/reserve", headers=auth_headers(viewer), data={"quantity": 1})
    assert res.status_code == 400
    res = client.post(f"/api/items/{item.id}/purchase", headers=auth_headers(viewer), data={"quantity": 1})
    assert res.status_code == 400


def test_unmark_clears_details_and_restores_availability(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)
    _mark(client, owner, item)

    res = client.delete(f"/api/items/{item.id}/mark-bought", headers=auth_headers(owner))
    assert res.status_code == 200
    db_session.expire_all()
    fresh = db_session.get(Item, item.id)
    assert fresh.bought_marked_at is None
    assert fresh.bought_by_name is None
    assert fresh.is_purchased is False


def test_unmark_keeps_purchased_flag_when_real_purchase_exists(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    buyer = create_user(db_session, "b@example.com", "buyer")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)
    db_session.add(Purchase(item_id=item.id, buyer_id=buyer.id, quantity=1))
    db_session.commit()
    _mark(client, owner, item)

    client.delete(f"/api/items/{item.id}/mark-bought", headers=auth_headers(owner))
    db_session.expire_all()
    assert db_session.get(Item, item.id).is_purchased is True


def test_unmark_when_not_marked_is_404(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)
    assert client.delete(f"/api/items/{item.id}/mark-bought", headers=auth_headers(owner)).status_code == 404


def test_vouchers_cannot_be_marked(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id, item_type="voucher")
    assert _mark(client, owner, item).status_code == 400


def test_owner_can_mark_as_bought_by_themselves(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    item = _item(db_session, wl, owner.id)

    res = client.post(
        f"/api/items/{item.id}/mark-bought",
        headers=auth_headers(owner),
        data={"bought_by_self": "true"},
    )
    assert res.status_code == 200
    assert res.json()["bought_by_name"] == "owner"
    assert res.json()["bought_by_email"] == "o@example.com"
    assert res.json()["bought_by_me"] is True

    seen = client.get(f"/api/lists/{wl.id}", headers=auth_headers(owner)).json()["items"][0]
    assert seen["bought_by_me"] is True


def test_bought_by_me_is_false_for_a_co_owner_looking_at_it(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    editor = create_user(db_session, "e@example.com", "editor")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, editor, "editor")
    item = _item(db_session, wl, owner.id)
    client.post(f"/api/items/{item.id}/mark-bought", headers=auth_headers(owner), data={"bought_by_self": "true"})

    seen = client.get(f"/api/lists/{wl.id}", headers=auth_headers(editor)).json()["items"][0]
    assert seen["bought_by_me"] is False
    assert seen["bought_by_name"] == "owner"


def test_treat_yo_self_awarded_after_three_self_purchases_on_own_list(client, db_session):
    from app.bootstrap import seed_achievements_if_needed

    seed_achievements_if_needed(db_session)
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    items = [_item(db_session, wl, owner.id) for _ in range(3)]

    awarded = []
    for item in items:
        res = client.post(
            f"/api/items/{item.id}/mark-bought",
            headers=auth_headers(owner),
            data={"bought_by_self": "true"},
        )
        awarded.append([a["name"] for a in res.json()["new_achievements"]])
    assert awarded == [[], [], ["Treat Yo Self"]]


def test_someone_else_purchases_do_not_count_towards_treat_yo_self(client, db_session):
    from app.bootstrap import seed_achievements_if_needed

    seed_achievements_if_needed(db_session)
    owner = create_user(db_session, "o@example.com", "owner")
    wl = create_wishlist(db_session, owner.id)
    for _ in range(3):
        item = _item(db_session, wl, owner.id)
        res = _mark(client, owner, item)
        assert res.json()["new_achievements"] == []


def test_co_owner_buying_from_someone_elses_list_is_not_self_gifting(client, db_session):
    from app.bootstrap import seed_achievements_if_needed

    seed_achievements_if_needed(db_session)
    owner = create_user(db_session, "o@example.com", "owner")
    editor = create_user(db_session, "e@example.com", "editor")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, editor, "editor")
    for _ in range(3):
        item = _item(db_session, wl, owner.id)
        res = client.post(
            f"/api/items/{item.id}/mark-bought",
            headers=auth_headers(editor),
            data={"bought_by_self": "true"},
        )
        assert res.json()["new_achievements"] == []


def test_marked_money_goal_stops_taking_contributions(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    viewer = create_user(db_session, "v@example.com", "viewer")
    wl = create_wishlist(db_session, owner.id)
    _share(db_session, wl, viewer, "viewer")
    goal = _item(db_session, wl, owner.id, item_type="money_goal", goal_amount=100.0)
    _mark(client, owner, goal)

    res = client.post(f"/api/items/{goal.id}/contribute", headers=auth_headers(viewer), data={"amount": 5})
    assert res.status_code == 400
