from datetime import datetime, timedelta, timezone
from app.core.email_templates import Email
from app.models.email_digest import EmailDigestNotice
from app.models.wishlist import Item, ItemWatch
from app.services.email_digest import enqueue, flush
from tests.conftest import create_user, create_wishlist


def test_durable_digest_groups_by_account_retries_and_rechecks_access(db_session):
    db = db_session
    owner = create_user(db, "owner@example.com", "owner")
    admin = create_user(db, "admin@example.com", "admin", is_admin=True)
    stranger = create_user(db, "stranger@example.com", "stranger")
    wl = create_wishlist(db, owner.id)
    items = [Item(title=title, owner_id=owner.id, wishlist_id=wl.id) for title in ("Lamp", "Kettle")]
    db.add_all(items)
    db.flush()
    db.add_all([ItemWatch(user_id=owner.id, item_id=item.id) for item in items])
    db.add(ItemWatch(user_id=stranger.id, item_id=items[0].id))
    db.commit()
    now = datetime(2026, 12, 25, 9, tzinfo=timezone.utc)
    for item in items:
        assert enqueue(db, owner.id, Email(item.title, "<script>important</script>", ""), audience="watcher",
                       item_id=item.id, event_key="failure", now=now)
        assert not enqueue(db, owner.id, Email(item.title, "duplicate", ""), audience="watcher",
                       item_id=item.id, event_key="failure", now=now)
    enqueue(db, stranger.id, Email("Private", "not authorized", ""), audience="watcher", item_id=items[0].id, now=now)
    enqueue(db, admin.id, Email("Tier", "Service outage", ""), audience="admin", now=now)
    db.commit()
    sent = []
    def deliver(*args):
        sent.append(args)
        return args[0] != owner.email
    assert flush(db, deliver, "https://example.test", now) == {"emails": 0, "failed": 0, "suppressed": 0}
    due = now + timedelta(hours=4)
    assert flush(db, deliver, "https://example.test", due) == {"emails": 1, "failed": 1, "suppressed": 1}
    assert len(sent) == 2
    owner_mail = next(m for m in sent if m[0] == owner.email)
    assert "Lamp" in owner_mail[2] and "Kettle" in owner_mail[2]
    assert "<script>" not in owner_mail[3] and "&lt;script&gt;" in owner_mail[3]
    assert not any(m[0] == stranger.email for m in sent)
    sent.clear()
    assert flush(db, lambda *m: sent.append(m) or True, "https://example.test", due)["emails"] == 1
    assert len(sent) == 1 and sent[0][0] == owner.email
    assert flush(db, lambda *_: False, "https://example.test", due)["emails"] == 0
    assert all(row.sent_at and not row.body for row in db.query(EmailDigestNotice).all())


def test_large_digest_includes_every_entry_title():
    from app.services.email_digest import grouped_mail, MAX_ENTRIES
    entries = [Email(f"Notice {i}", "body", "") for i in range(MAX_ENTRIES+10)]
    result = grouped_mail("Reader", "Updates", entries, "https://example.test")
    assert all(f"Notice {i}" in result.text and f"Notice {i}" in result.html for i in range(MAX_ENTRIES+10))


def test_birthdays_group_multiple_people_in_one_recipient_message(db_session, monkeypatch):
    import os, sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))
    import tasks
    from tests.conftest import TestingSessionLocal
    from tests.santa_helpers import make_group
    from types import SimpleNamespace
    owner = create_user(db_session, "owner@example.com", "owner")
    friends = [create_user(db_session, f"person{i}@example.com", f"person{i}") for i in range(2)]
    for friend in friends:
        friend.birthday = (datetime.utcnow() + timedelta(days=7)).date().replace(year=2000)
        friend.notify_birthday_reminders = False
    db_session.commit()
    make_group(db_session, owner, friends)
    sent = []
    monkeypatch.setattr(tasks, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(tasks, "send_email", SimpleNamespace(delay=lambda *m: sent.append(m)))
    tasks.send_birthday_notifications.run()
    assert len(sent) == 1 and sent[0][0] == owner.email
    assert "person0" in sent[0][2] and "person1" in sent[0][2]


def test_feedback_admin_digest_keeps_report_text_out_of_outbox(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    assert client.post("/api/bugs", data={"description":"secret test description","page_url":"https://example.test/share/private-token"}).status_code == 200
    assert client.post("/api/bugs", data={"description":"second private entry","report_type":"feature"}).status_code == 200
    rows = db_session.query(EmailDigestNotice).filter_by(user_id=admin.id).all()
    assert len(rows) == 2
    assert all("private-token" not in r.body and "secret test" not in r.body and "second private" not in r.body for r in rows)
