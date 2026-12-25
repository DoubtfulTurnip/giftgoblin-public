import pytest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models.group import (
    GroupMember,
    SecretSantaAssignment,
    SecretSantaExclusion,
    SecretSantaParticipant,
)
from app.models.wishlist import GuestWishlistShare
from app.services import santa
from tests.conftest import auth_headers, create_user, create_wishlist
from tests.santa_helpers import add_assignment, make_event, make_group


@pytest.fixture(autouse=True)
def sent_emails(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.core.mailer.send_email",
        lambda to, subject, text_body, html_body=None: sent.append((to, subject, text_body)),
    )
    monkeypatch.setattr("app.services.santa_mail._dispatch", lambda fn, *args: fn(*args))
    return sent


def setup(db, members=1, **kw):
    owner = create_user(db, "owner@example.com", "owner")
    others = [create_user(db, f"m{i}@example.com", f"member{i}") for i in range(members)]
    group = make_group(db, owner, others)
    event = make_event(db, group, owner, **kw)
    return owner, others, group, event


def base(group, event):
    return f"/api/groups/{group.id}/secret-santa/{event.id}"


def parts(db, event):
    db.expire_all()
    return {p.display_name: p for p in db.query(SecretSantaParticipant).filter_by(event_id=event.id)}


def add_guests(db, event, names):
    out = []
    for name in names:
        p, token = santa.join_as_guest(db, event, name, None, None, None)
        out.append((p, token))
    return out


def assignments(db, event):
    db.expire_all()
    return db.query(SecretSantaAssignment).filter_by(event_id=event.id).all()


def draw(client, group, event, user):
    return client.post(f"{base(group, event)}/draw", headers=auth_headers(user))


def test_mixed_draw_is_a_derangement_and_honours_member_guest_exclusion(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    guests = add_guests(db_session, event, ["Gina", "Gus", "Gwen"])
    p = parts(db_session, event)
    member, gina = p["member0"], p["Gina"]
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=member.id, participant_b_id=gina.id))
    db_session.commit()
    r = draw(client, group, event, owner)
    assert r.status_code == 200, r.text
    rows = assignments(db_session, event)
    assert len(rows) == 5
    assert {a.giver_participant_id for a in rows} == {a.receiver_participant_id for a in rows}
    assert all(a.giver_participant_id != a.receiver_participant_id for a in rows)
    pairs = {(a.giver_participant_id, a.receiver_participant_id) for a in rows}
    assert (member.id, gina.id) not in pairs and (gina.id, member.id) not in pairs
    for a in rows:
        giver = db_session.get(SecretSantaParticipant, a.giver_participant_id)
        assert a.giver_id == giver.user_id
    db_session.refresh(event)
    assert event.status == "drawn"


def test_removed_member_not_drawn_or_reseeded(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    gone = parts(db_session, event)["member1"]
    r = client.delete(f"{base(group, event)}/participants/{gone.id}", headers=auth_headers(owner))
    assert r.status_code == 200
    assert draw(client, group, event, owner).status_code == 200
    rows = assignments(db_session, event)
    assert len(rows) == 2
    ids = {a.giver_participant_id for a in rows}
    assert gone.id not in ids
    db_session.expire_all()
    removed = db_session.query(SecretSantaParticipant).filter_by(event_id=event.id, user_id=others[1].id).all()
    assert len(removed) == 1 and removed[0].status == "removed"


def test_opted_out_never_drawn(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    out = parts(db_session, event)["member0"]
    out.status = "opted_out"
    db_session.commit()
    assert draw(client, group, event, owner).status_code == 200
    rows = assignments(db_session, event)
    assert len(rows) == 2
    for a in rows:
        assert out.id not in (a.giver_participant_id, a.receiver_participant_id)


def test_two_participants_swap(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    assert draw(client, group, event, owner).status_code == 200
    rows = assignments(db_session, event)
    assert {(a.giver_participant_id, a.receiver_participant_id) for a in rows} == {
        (rows[0].giver_participant_id, rows[0].receiver_participant_id),
        (rows[0].receiver_participant_id, rows[0].giver_participant_id),
    }
    assert len(rows) == 2


def test_fewer_than_two_is_400(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    r = draw(client, group, event, owner)
    assert r.status_code == 400
    assert assignments(db_session, event) == []


def test_impossible_exclusions_422_and_nothing_written(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    p = parts(db_session, event)
    a, b, c = p["owner"], p["member0"], p["member1"]
    for x, y in ((a, b), (a, c)):
        db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=x.id, participant_b_id=y.id))
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=b.id, participant_b_id=c.id))
    db_session.commit()
    r = draw(client, group, event, owner)
    assert r.status_code == 422
    assert "Could not find a valid assignment" in r.json()["detail"]
    assert assignments(db_session, event) == []
    db_session.refresh(event)
    assert event.status == "pending"


def test_second_draw_rejected(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    assert draw(client, group, event, owner).status_code == 200
    r = draw(client, group, event, owner)
    assert r.status_code == 400
    assert r.json()["detail"] == "Draw has already been performed"


def test_run_draw_service_error_leaves_event_pending(db_session):
    owner, others, group, event = setup(db_session, members=0)
    try:
        santa.run_draw(db_session, event)
    except santa.SantaError as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("expected SantaError")
    db_session.refresh(event)
    assert event.status == "pending"


def test_legacy_my_assignment_old_shape(client, db_session):
    owner, others, group, event = setup(db_session, members=1, budget=25, currency="GBP")
    assert client.get(f"{base(group, event)}/my-assignment", headers=auth_headers(owner)).status_code == 400
    assert draw(client, group, event, owner).status_code == 200
    r = client.get(f"{base(group, event)}/my-assignment", headers=auth_headers(owner))
    assert r.status_code == 200
    assert r.json() == {
        "assigned": True,
        "receiver": {"id": others[0].id, "username": "member0", "full_name": None},
        "budget": 25.0,
        "currency": "GBP",
    }


def test_legacy_my_assignment_guest_receiver(client, db_session):
    owner, others, group, event = setup(db_session, members=0)
    add_guests(db_session, event, ["Gina"])
    assert draw(client, group, event, owner).status_code == 200
    r = client.get(f"{base(group, event)}/my-assignment", headers=auth_headers(owner))
    assert r.json()["receiver"] == {"id": None, "username": "Gina", "full_name": "Gina"}


def test_legacy_my_assignment_locked_with_pin(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    santa.set_pin(db_session, parts(db_session, event)["owner"], "1234")
    assert draw(client, group, event, owner).status_code == 200
    r = client.get(f"{base(group, event)}/my-assignment", headers=auth_headers(owner))
    assert r.json() == {"assigned": True, "locked": True}


def test_legacy_my_assignment_not_in_draw(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    parts(db_session, event)["member1"].status = "opted_out"
    db_session.commit()
    assert draw(client, group, event, owner).status_code == 200
    r = client.get(f"{base(group, event)}/my-assignment", headers=auth_headers(others[1]))
    assert r.json() == {"assigned": False, "message": "You are not part of this draw"}


def test_legacy_opt_out_and_in_flip_participant(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    h = auth_headers(others[0])
    r = client.post(f"{base(group, event)}/opt-out", headers=h)
    assert r.status_code == 200 and r.json() == {"opted_out": True}
    assert parts(db_session, event)["member0"].status == "opted_out"
    r = client.delete(f"{base(group, event)}/opt-out", headers=h)
    assert r.json() == {"opted_out": False}
    assert parts(db_session, event)["member0"].status == "in"


def test_legacy_opt_out_after_draw_400(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    assert draw(client, group, event, owner).status_code == 200
    h = auth_headers(others[0])
    assert client.post(f"{base(group, event)}/opt-out", headers=h).status_code == 400
    assert client.delete(f"{base(group, event)}/opt-out", headers=h).status_code == 400


def test_legacy_detail_reflects_participants(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    add_guests(db_session, event, ["Gina"])
    p = parts(db_session, event)
    p["member0"].status = "opted_out"
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=p["owner"].id, participant_b_id=p["member1"].id))
    db_session.add(SecretSantaExclusion(event_id=event.id, participant_a_id=p["owner"].id, participant_b_id=p["Gina"].id))
    db_session.commit()
    r = client.get(base(group, event), headers=auth_headers(others[0]))
    body = r.json()
    assert body["opted_out"] is True
    assert body["opt_out_count"] == 1
    assert body["participant_count"] == 3
    assert body["exclusions"] == []
    r = client.get(base(group, event), headers=auth_headers(owner))
    body = r.json()
    assert body["is_creator"] is True
    assert len(body["exclusions"]) == 1
    ex = body["exclusions"][0]
    assert set(ex) == {"id", "user_a", "user_b"}
    assert ex["user_a"] == {"id": owner.id, "username": "owner"}
    assert ex["user_b"] == {"id": others[1].id, "username": "member1"}


def test_legacy_exclusion_with_user_ids(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    r = client.post(
        f"{base(group, event)}/exclusions",
        data={"user_a_id": others[0].id, "user_b_id": others[1].id},
        headers=auth_headers(owner),
    )
    assert r.status_code == 200, r.text
    p = parts(db_session, event)
    body = r.json()
    assert body["user_a_id"] == others[0].id and body["user_b_id"] == others[1].id
    assert body["participant_a_id"] == p["member0"].id and body["participant_b_id"] == p["member1"].id
    assert set(body) == {"id", "user_a_id", "user_b_id", "participant_a_id", "participant_b_id"}


def test_exclusion_with_participant_ids_for_guest(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    (gina, _), = add_guests(db_session, event, ["Gina"])
    p = parts(db_session, event)
    r = client.post(
        f"{base(group, event)}/exclusions",
        data={"participant_a_id": p["member0"].id, "participant_b_id": gina.id},
        headers=auth_headers(owner),
    )
    assert r.status_code == 200, r.text
    assert r.json()["user_a_id"] == others[0].id
    assert r.json()["user_b_id"] is None
    assert r.json()["participant_b_id"] == gina.id


def test_exclusion_rules(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    p = parts(db_session, event)
    url = f"{base(group, event)}/exclusions"
    h = auth_headers(owner)
    a, b = p["member0"].id, p["member1"].id
    assert client.post(url, data={"participant_a_id": a, "participant_b_id": a}, headers=h).status_code == 400
    assert client.post(url, data={"participant_a_id": a}, headers=h).status_code == 422
    assert client.post(url, data={"participant_a_id": a, "participant_b_id": 99999}, headers=h).status_code == 404
    assert client.post(url, data={"participant_a_id": a, "participant_b_id": b}, headers=h).status_code == 200
    assert client.post(url, data={"participant_a_id": b, "participant_b_id": a}, headers=h).status_code == 400
    assert client.post(url, data={"participant_a_id": a, "participant_b_id": b}, headers=auth_headers(others[0])).status_code == 403
    other_event = make_event(db_session, group, owner)
    foreign = parts(db_session, other_event)["member1"].id
    assert client.post(url, data={"participant_a_id": a, "participant_b_id": foreign}, headers=h).status_code == 404


def test_exclusion_needs_three_active(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    p = parts(db_session, event)
    p["member1"].status = "opted_out"
    db_session.commit()
    r = client.post(
        f"{base(group, event)}/exclusions",
        data={"participant_a_id": p["owner"].id, "participant_b_id": p["member0"].id},
        headers=auth_headers(owner),
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Exclusions require at least 3 active participants"


def test_exclusion_after_draw_400(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    assert draw(client, group, event, owner).status_code == 200
    p = parts(db_session, event)
    r = client.post(
        f"{base(group, event)}/exclusions",
        data={"participant_a_id": p["owner"].id, "participant_b_id": p["member0"].id},
        headers=auth_headers(owner),
    )
    assert r.status_code == 400










def test_cancel_deactivates_santa_shares(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    p = parts(db_session, event)
    wl = create_wishlist(db_session, owner.id)
    share = GuestWishlistShare(wishlist_id=wl.id, token="tok1", secret_santa_participant_id=p["member0"].id)
    db_session.add(share)
    db_session.commit()
    sid = share.id
    r = client.delete(base(group, event), headers=auth_headers(owner))
    assert r.status_code == 200
    db_session.expire_all()
    assert db_session.get(GuestWishlistShare, sid).is_active is False


def test_draw_emails_every_participant_with_an_address(client, db_session, sent_emails):
    owner, others, group, event = setup(db_session, members=2)
    (gina, _), = add_guests(db_session, event, ["Gina"])
    santa.update_participant(db_session, gina, email="gina@example.com", set_email=True)
    santa.set_pin(db_session, parts(db_session, event)["member1"], "1234")
    assert draw(client, group, event, owner).status_code == 200
    recipients = sorted(to for to, _, _ in sent_emails)
    assert recipients == ["gina@example.com", "m0@example.com", "m1@example.com", "owner@example.com"]
    assert all("draw" in body and "/santa/me/" not in body for _, _, body in sent_emails)


def test_draw_lock_refreshes_stale_event(client, db_session):
    import asyncio

    from fastapi import HTTPException

    from app.api.secret_santa import draw_secret_santa
    from tests.conftest import TestingSessionLocal

    owner, others, group, event = setup(db_session, members=2)
    db_session.refresh(owner)
    db_session.refresh(group)
    assert event.status == "pending"
    other = TestingSessionLocal()
    try:
        other.execute(text("UPDATE secret_santa_events SET status = 'drawn' WHERE id = :i"), {"i": event.id})
        other.commit()
    finally:
        other.close()
    assert event.status == "pending"
    with pytest.raises(HTTPException) as exc:
        asyncio.run(draw_secret_santa(group.id, event.id, current_user=owner, db=db_session))
    assert exc.value.status_code == 400
    assert exc.value.detail == "Draw has already been performed"
    assert assignments(db_session, event) == []


def test_run_draw_integrity_error_becomes_already_drawn(db_session, monkeypatch):
    owner, others, group, event = setup(db_session, members=2)
    real_commit = db_session.commit

    def boom():
        db_session.rollback()
        db_session.execute(text("UPDATE secret_santa_events SET status = 'drawn' WHERE id = :i"), {"i": event.id})
        real_commit()
        raise IntegrityError("x", {}, Exception("dup"))

    monkeypatch.setattr(db_session, "commit", boom)
    with pytest.raises(santa.SantaError) as exc:
        santa.run_draw(db_session, event)
    assert exc.value.status_code == 400
    assert exc.value.detail == "Draw has already been performed"


def test_run_draw_seed_does_not_commit(db_session, monkeypatch):
    owner, others, group, event = setup(db_session, members=1)
    late = create_user(db_session, "late@example.com", "late")
    db_session.add(GroupMember(group_id=group.id, user_id=late.id))
    db_session.commit()
    commits = []
    real_commit = db_session.commit
    monkeypatch.setattr(db_session, "commit", lambda: (commits.append(1), real_commit())[1])
    santa.run_draw(db_session, event)
    assert len(commits) == 1
    assert len(assignments(db_session, event)) == 3


def add_late_member(db, group):
    late = create_user(db, "late@example.com", "late")
    db.add(GroupMember(group_id=group.id, user_id=late.id))
    db.commit()
    return late


def test_unseeded_member_can_opt_out_and_in_and_is_counted(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    late = add_late_member(db_session, group)
    h = auth_headers(late)
    detail = client.get(base(group, event), headers=h).json()
    assert detail["participant_count"] == 3
    assert client.post(f"{base(group, event)}/opt-out", headers=h).json() == {"opted_out": True}
    assert client.get(base(group, event), headers=h).json()["opted_out"] is True
    assert client.delete(f"{base(group, event)}/opt-out", headers=h).json() == {"opted_out": False}


def test_unseeded_member_opt_out_without_prior_get(client, db_session):
    owner, others, group, event = setup(db_session, members=1)
    late = add_late_member(db_session, group)
    assert client.post(f"{base(group, event)}/opt-out", headers=auth_headers(late)).status_code == 200
    assert parts(db_session, event)["late"].status == "opted_out"


def test_exclusion_for_unseeded_member(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    late = add_late_member(db_session, group)
    r = client.post(
        f"{base(group, event)}/exclusions",
        data={"user_a_id": late.id, "user_b_id": others[0].id},
        headers=auth_headers(owner),
    )
    assert r.status_code == 200, r.text
    assert r.json()["user_a_id"] == late.id


def test_removed_member_still_refused_on_opt_out(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    gone = parts(db_session, event)["member0"]
    assert client.delete(f"{base(group, event)}/participants/{gone.id}", headers=auth_headers(owner)).status_code == 200
    r = client.post(f"{base(group, event)}/opt-out", headers=auth_headers(others[0]))
    assert r.status_code == 404
    assert parts(db_session, event)["member0"].status == "removed"


def test_event_from_another_group_is_404(client, db_session):
    owner, others, group, event = setup(db_session, members=2)
    other_group = make_group(db_session, owner, others)
    h = auth_headers(owner)
    assert client.get(f"/api/groups/{other_group.id}/secret-santa/{event.id}", headers=h).status_code == 404
    assert client.delete(f"/api/groups/{other_group.id}/secret-santa/{event.id}", headers=h).status_code == 404
    assert client.get(f"/api/groups/{other_group.id}/secret-santa/{event.id}/my-assignment", headers=h).status_code == 404
    db_session.refresh(event)
    assert db_session.get(type(event), event.id) is not None



