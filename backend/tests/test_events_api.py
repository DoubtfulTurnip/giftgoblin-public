from datetime import datetime, timezone

from app.services import santa
from tests.conftest import auth_headers, create_user
from tests.santa_helpers import make_event, make_group


def listing(client, user):
    r = client.get("/api/events", headers=auth_headers(user))
    assert r.status_code == 200
    return r.json()


def test_unauthenticated_401(client):
    assert client.get("/api/events").status_code == 401


def test_empty_list(client, db_session):
    user = create_user(db_session, "u@example.com", "u")
    assert listing(client, user) == []


def test_member_sees_group_events_with_shape(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    member = create_user(db_session, "m@example.com", "member")
    group = make_group(db_session, owner, [member])
    event = make_event(db_session, group, owner, name="Xmas", budget=20, currency="GBP")
    items = listing(client, member)
    assert len(items) == 1
    item = items[0]
    assert set(item) == {
        "id", "name", "status", "budget", "currency", "draw_date",
        "created_at", "group", "is_organiser", "is_member", "my_status",
    }
    assert item["id"] == event.id and item["name"] == "Xmas" and item["budget"] == 20
    assert item["group"] == {"id": group.id, "name": group.name}
    assert item["is_organiser"] is False
    assert item["my_status"] == "in"


def test_organiser_flag(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    group = make_group(db_session, owner)
    make_event(db_session, group, owner)
    assert listing(client, owner)[0]["is_organiser"] is True


def test_non_member_does_not_see_events(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    stranger = create_user(db_session, "s@example.com", "stranger")
    group = make_group(db_session, owner)
    make_event(db_session, group, owner)
    assert listing(client, stranger) == []


def test_linked_participant_outside_group_sees_event(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    outsider = create_user(db_session, "out@example.com", "outsider")
    group = make_group(db_session, owner)
    event = make_event(db_session, group, owner)
    p, _ = santa.join_as_guest(db_session, event, "Out", "out@example.com", None, None)
    p.user_id = outsider.id
    db_session.commit()
    items = listing(client, outsider)
    assert [i["id"] for i in items] == [event.id]
    assert items[0]["my_status"] == "in" and items[0]["is_organiser"] is False
    p.status = "opted_out"
    db_session.commit()
    assert listing(client, outsider)[0]["my_status"] == "opted_out"


def test_removed_participant_excluded(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    outsider = create_user(db_session, "out@example.com", "outsider")
    group = make_group(db_session, owner)
    event = make_event(db_session, group, owner)
    p, _ = santa.join_as_guest(db_session, event, "Out", "out@example.com", None, None)
    p.user_id = outsider.id
    p.status = "removed"
    db_session.commit()
    assert listing(client, outsider) == []


def test_no_duplicates_newest_first_and_no_secrets(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    member = create_user(db_session, "m@example.com", "member")
    group = make_group(db_session, owner, [member])
    first = make_event(db_session, group, owner, name="First")
    second = make_event(db_session, group, owner, name="Second")
    r = client.get("/api/events", headers=auth_headers(member))
    assert [i["name"] for i in r.json()] == ["Second", "First"]
    low = r.text.lower()
    for word in ("token", "assignment", "participants", "receiver", "giver"):
        assert word not in low


def test_is_member_true_for_member_false_for_linked_non_member(client, db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    member = create_user(db_session, "m@example.com", "member")
    outsider = create_user(db_session, "out@example.com", "outsider")
    group = make_group(db_session, owner, [member])
    event = make_event(db_session, group, owner)
    p, _ = santa.join_as_guest(db_session, event, "Out", "out@example.com", None, None)
    p.user_id = outsider.id
    db_session.commit()
    assert listing(client, member)[0]["is_member"] is True
    assert listing(client, outsider)[0]["is_member"] is False
