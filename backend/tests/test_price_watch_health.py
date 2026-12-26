import os
import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core import price_health
from app.core.app_settings import get_or_create_app_settings
from app.core.email_templates import (
    price_watch_paused_admin_email,
    price_watch_paused_email,
    price_watch_warning_email,
)
from app.models.wishlist import Item, ItemWatch

from .conftest import TestingSessionLocal, auth_headers, create_user, create_wishlist

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))


@pytest.fixture
def tasks_module(monkeypatch):
    import tasks

    monkeypatch.setattr(tasks, "SessionLocal", TestingSessionLocal)
    return tasks


@pytest.fixture
def sent(monkeypatch, tasks_module):
    emails = []
    from app.services import email_digest
    from app.models.user import User
    original = email_digest.enqueue
    def capture(db, user_id, mail, **kwargs):
        queued = original(db, user_id, mail, **kwargs)
        if queued:
            emails.append((db.get(User, user_id).email, mail.subject, mail.text, mail.html))
        return queued
    monkeypatch.setattr(email_digest, 'enqueue', capture)
    return emails


def make_item(db, owner, title="Kettle", watchers=(), **overrides):
    wishlist = create_wishlist(db, owner.id)
    item = Item(title=title, url=f"https://shop.example/{title.lower()}", wishlist_id=wishlist.id,
                owner_id=owner.id, **overrides)
    db.add(item)
    db.commit()
    for watcher in watchers:
        db.add(ItemWatch(item_id=item.id, user_id=watcher.id))
    db.commit()
    return item


def fail(tasks, item_id, reason="blocked", times=1):
    for _ in range(times):
        db = TestingSessionLocal()
        try:
            tasks._record_price_failure(db, item_id, reason)
        finally:
            db.close()


def reload(db, item):
    db.expire_all()
    return db.get(Item, item.id)


def test_failures_below_the_warning_threshold_stay_quiet(db_session, tasks_module, sent):
    owner = create_user(db_session, "owner@example.com", "owner")
    item = make_item(db_session, owner, watchers=[owner])

    fail(tasks_module, item.id, "blocked", times=2)

    item = reload(db_session, item)
    assert item.price_fail_count == 2 and item.price_fail_reason == "blocked"
    assert item.price_fail_since is not None and item.price_warned_at is None
    assert sent == []


def test_third_failure_warns_every_watcher_once_with_the_reason(db_session, tasks_module, sent):
    owner = create_user(db_session, "owner@example.com", "owner")
    friend = create_user(db_session, "friend@example.com", "friend")
    item = make_item(db_session, owner, watchers=[owner, friend])

    fail(tasks_module, item.id, "page_gone", times=3)

    assert sorted(mail[0] for mail in sent) == ["friend@example.com", "owner@example.com"]
    to, subject, text, html = sent[0]
    assert "Kettle" in subject
    assert "The page no longer exists" in text and "The page no longer exists" in html
    assert "4 more failed checks" in text

    fail(tasks_module, item.id, "page_gone", times=1)
    assert len(sent) == 2
    item = reload(db_session, item)
    assert item.price_warned_at is not None and item.price_paused_at is None


def test_seventh_failure_pauses_and_tells_watchers_and_admins_separately(db_session, tasks_module, sent):
    owner = create_user(db_session, "owner@example.com", "owner")
    friend = create_user(db_session, "friend@example.com", "friend")
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    item = make_item(db_session, owner, watchers=[owner, friend])

    fail(tasks_module, item.id, "no_price", times=7)

    paused = [mail for mail in sent if "paused" in mail[1]]
    assert sorted(mail[0] for mail in paused) == ["admin@example.com", "friend@example.com", "owner@example.com"]
    admin_mail = next(mail for mail in paused if mail[0] == admin.email)
    watcher_mail = next(mail for mail in paused if mail[0] == friend.email)
    assert "Admin panel" in admin_mail[2] and "Everyone watching it (2)" in admin_mail[2]
    assert "Admin panel" not in watcher_mail[2]
    assert "The page loads but shows no price" in watcher_mail[2]
    item = reload(db_session, item)
    assert item.price_paused_at is not None and item.price_fail_count == 7

    before = len(sent)
    fail(tasks_module, item.id, "no_price", times=2)
    assert len(sent) == before


def test_an_item_nobody_watches_pauses_without_sending_email(db_session, tasks_module, sent):
    owner = create_user(db_session, "owner@example.com", "owner")
    create_user(db_session, "admin@example.com", "admin", is_admin=True)
    item = make_item(db_session, owner)

    fail(tasks_module, item.id, "blocked", times=7)

    assert sent == []
    assert reload(db_session, item).price_paused_at is not None


def test_admin_thresholds_control_when_users_are_told(db_session, tasks_module, sent):
    owner = create_user(db_session, "owner@example.com", "owner")
    settings = get_or_create_app_settings(db_session)
    settings.price_warn_after, settings.price_pause_after = 1, 2
    db_session.add(settings)
    db_session.commit()
    item = make_item(db_session, owner, watchers=[owner])

    fail(tasks_module, item.id, "timeout")
    assert [mail[1] for mail in sent] == ["GiftGoblin: Price checks are failing for Kettle"]
    fail(tasks_module, item.id, "timeout")
    assert sent[-1][1] == "GiftGoblin: Price watching paused for Kettle"
    assert reload(db_session, item).price_paused_at is not None


def test_nonsense_thresholds_fall_back_to_the_defaults():
    assert price_health.thresholds(5, 5) == (3, 7)
    assert price_health.thresholds(0, 7) == (3, 7)
    assert price_health.thresholds(None, None) == (3, 7)
    assert price_health.thresholds(2, 10) == (2, 10)


@pytest.mark.parametrize("result,kwargs,expected", [
    ({"_method": "failed", "_error": "HTTP 404"}, {}, "page_gone"),
    ({"_method": "failed", "_error": "HTTP 410"}, {}, "page_gone"),
    ({"_method": "failed", "_tried": ["curl_cffi"]}, {}, "blocked"),
    ({"_method": "failed", "_error": "soft_time_limit"}, {}, "timeout"),
    ({"_method": "byparr", "title": "Kettle"}, {}, "no_price"),
    (None, {"timed_out": True}, "timeout"),
    (None, {"errored": True}, "service_error"),
])
def test_failures_are_explained_in_one_of_five_plain_ways(result, kwargs, expected):
    assert price_health.classify_failure(result, **kwargs) == expected
    assert price_health.reason_label(expected) and price_health.reason_help(expected)


def test_unknown_reasons_still_read_sensibly():
    assert price_health.reason_label("something_new") == "Price checks are failing"


def test_price_check_failures_store_a_plain_reason(db_session, tasks_module, sent, monkeypatch):
    owner = create_user(db_session, "owner@example.com", "owner")
    item = make_item(db_session, owner, watchers=[owner])
    outcomes = [
        ({"_method": "failed", "_error": "HTTP 404"}, "page_gone"),
        ({"_method": "failed", "_tried": ["curl_cffi"]}, "blocked"),
        ({"_method": "byparr", "title": "Kettle"}, "no_price"),
    ]
    for result, expected in outcomes:
        monkeypatch.setattr(tasks_module, "_run_scraping_tiers", lambda url, job_id=None, result=result, **kw: result)
        tasks_module.scrape_item_price.run(item.id, item.url)
        assert reload(db_session, item).price_fail_reason == expected
    assert reload(db_session, item).price_fail_count == 3


def test_a_timeout_counts_as_a_failure(db_session, tasks_module, sent, monkeypatch):
    from celery.exceptions import SoftTimeLimitExceeded

    owner = create_user(db_session, "owner@example.com", "owner")
    item = make_item(db_session, owner)

    def slow(url, job_id=None, **kwargs):
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(tasks_module, "_run_scraping_tiers", slow)
    tasks_module.scrape_item_price.run(item.id, item.url)

    item = reload(db_session, item)
    assert (item.price_fail_count, item.price_fail_reason) == (1, "timeout")


def test_only_the_last_retry_of_a_crashing_check_counts(db_session, tasks_module, sent, monkeypatch):
    owner = create_user(db_session, "owner@example.com", "owner")
    item = make_item(db_session, owner)

    def crash(url, job_id=None, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(tasks_module, "_run_scraping_tiers", crash)
    with pytest.raises(RuntimeError):
        tasks_module.scrape_item_price.run(item.id, item.url)
    assert reload(db_session, item).price_fail_count == 0

    monkeypatch.setattr(tasks_module.scrape_item_price, "max_retries", 0)
    with pytest.raises(RuntimeError):
        tasks_module.scrape_item_price.run(item.id, item.url)
    item = reload(db_session, item)
    assert (item.price_fail_count, item.price_fail_reason) == (1, "service_error")


def test_paused_items_are_left_out_of_daily_and_weekly_checks(db_session, tasks_module, monkeypatch):
    owner = create_user(db_session, "owner@example.com", "owner")
    now = datetime.utcnow()
    healthy = make_item(db_session, owner, title="Healthy", watchers=[owner])
    make_item(db_session, owner, title="WatchedPaused", watchers=[owner], price_paused_at=now)
    make_item(db_session, owner, title="IdlePaused", price_paused_at=now)
    idle = make_item(db_session, owner, title="Idle")
    flagged = make_item(db_session, owner, title="Flagged", watchers=[owner], url_status="broken")
    queued = []
    monkeypatch.setattr(
        tasks_module.scrape_item_price, "apply_async",
        lambda args=None, **kwargs: queued.append(args[0]),
    )

    tasks_module.check_all_item_prices.run()
    assert sorted(queued) == sorted([healthy.id, flagged.id])

    queued.clear()
    tasks_module.check_unwatch_item_prices.run()
    assert queued == [idle.id]


def _paused(db, owner, title, failures=7, **overrides):
    return make_item(db, owner, title=title, price_fail_count=failures, price_fail_reason="blocked",
                     price_fail_since=datetime.utcnow(), price_paused_at=datetime.utcnow(),
                     price_warned_at=datetime.utcnow(), **overrides)


def test_admin_sees_paused_and_struggling_items_with_plain_reasons(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    owner = create_user(db_session, "owner@example.com", "owner", )
    paused = _paused(db_session, owner, "Paused", watchers=[owner, admin])
    struggling = make_item(db_session, owner, title="Struggling", price_fail_count=4, price_fail_reason="no_price",
                           price_warned_at=datetime.utcnow())
    make_item(db_session, owner, title="Quiet", price_fail_count=1, price_fail_reason="blocked")

    response = client.get("/api/admin/price-watch", headers=auth_headers(admin))

    assert response.status_code == 200
    body = response.json()
    assert (body["paused"], body["struggling"]) == (1, 1)
    assert body["settings"] == {"warn_after": 3, "pause_after": 7}
    assert [row["title"] for row in body["items"]] == ["Paused", "Struggling"]
    first, second = body["items"]
    assert first["id"] == paused.id and first["state"] == "paused" and first["watchers"] == 2
    assert first["reason"] == "The store is blocking us" and first["failures"] == 7
    assert first["owner"] == "owner"
    assert second["id"] == struggling.id and second["state"] == "struggling"
    assert second["reason"] == "The page loads but shows no price"


def test_price_watch_admin_endpoints_need_an_admin(client, db_session):
    user = create_user(db_session, "user@example.com", "user")
    for method, path in [("get", "/api/admin/price-watch"), ("post", "/api/admin/price-watch/clear-all"),
                         ("post", "/api/admin/price-watch/1/clear"), ("get", "/api/admin/price-watch/settings")]:
        assert getattr(client, method)(path, headers=auth_headers(user)).status_code == 403


def test_admin_can_clear_one_item(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    owner = create_user(db_session, "owner@example.com", "owner")
    one = _paused(db_session, owner, "One")
    two = _paused(db_session, owner, "Two")

    response = client.post(f"/api/admin/price-watch/{one.id}/clear", headers=auth_headers(admin))

    assert response.status_code == 200 and response.json() == {"cleared": 1}
    one, two = reload(db_session, one), reload(db_session, two)
    assert (one.price_fail_count, one.price_fail_reason, one.price_paused_at, one.price_warned_at) == (0, None, None, None)
    assert two.price_paused_at is not None
    assert client.post("/api/admin/price-watch/9999/clear", headers=auth_headers(admin)).status_code == 404


def test_admin_can_clear_every_paused_item_but_not_the_struggling_ones(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    owner = create_user(db_session, "owner@example.com", "owner")
    one = _paused(db_session, owner, "One")
    two = _paused(db_session, owner, "Two")
    struggling = make_item(db_session, owner, title="Struggling", price_fail_count=4, price_fail_reason="blocked",
                           price_warned_at=datetime.utcnow())

    response = client.post("/api/admin/price-watch/clear-all", headers=auth_headers(admin))

    assert response.json() == {"cleared": 2}
    assert reload(db_session, one).price_paused_at is None and reload(db_session, two).price_paused_at is None
    assert reload(db_session, struggling).price_warned_at is not None


def test_admin_can_change_the_thresholds(client, db_session):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    headers = auth_headers(admin)

    assert client.get("/api/admin/price-watch/settings", headers=headers).json() == {"warn_after": 3, "pause_after": 7}
    ok = client.put("/api/admin/price-watch/settings", json={"warn_after": 2, "pause_after": 10}, headers=headers)
    assert ok.status_code == 200 and ok.json() == {"warn_after": 2, "pause_after": 10}
    assert client.get("/api/admin/price-watch/settings", headers=headers).json() == {"warn_after": 2, "pause_after": 10}

    for bad in [{"warn_after": 5, "pause_after": 5}, {"warn_after": 0, "pause_after": 5},
                {"warn_after": 3, "pause_after": 61}, {"warn_after": 8, "pause_after": 4}]:
        assert client.put("/api/admin/price-watch/settings", json=bad, headers=headers).status_code == 400


def test_changing_an_items_link_restarts_price_watching(client, db_session, monkeypatch):
    from app.api import items as items_api

    monkeypatch.setattr(items_api, "validate_safe_url", lambda url: None)
    owner = create_user(db_session, "owner@example.com", "owner")
    item = _paused(db_session, owner, "Kettle")
    headers = auth_headers(owner)

    same = client.put(f"/api/items/{item.id}", data={"url": item.url}, headers=headers)
    assert same.status_code == 200
    assert reload(db_session, item).price_paused_at is not None

    changed = client.put(f"/api/items/{item.id}", data={"url": "https://shop.example/new-kettle"}, headers=headers)
    assert changed.status_code == 200
    item = reload(db_session, item)
    assert (item.price_fail_count, item.price_fail_reason, item.price_paused_at, item.price_warned_at) == (0, None, None, None)


def test_price_watch_emails_explain_the_problem_and_escape_titles():
    title = "<b>Kettle</b> & Co"
    warning = price_watch_warning_email("Sam", title, "The store is blocking us", "Detail here.", 3, 4, 5, 6,
                                        "https://gg.example")
    paused = price_watch_paused_email("Sam", title, "The store is blocking us", "Detail here.", 7, 5, 6,
                                      "https://gg.example")
    admin = price_watch_paused_admin_email("Ada", title, "The store is blocking us", "Detail here.", 7, 2, 5, 6,
                                           "https://gg.example")

    for mail in (warning, paused, admin):
        assert "<b>Kettle</b>" not in mail.html and "&lt;b&gt;Kettle&lt;/b&gt;" in mail.html
        assert "The store is blocking us" in mail.html and "The store is blocking us" in mail.text
        assert "https://gg.example/wishlists/5?item=6" in mail.html
        assert "—" not in mail.text
    assert "https://gg.example/admin" in admin.html and "https://gg.example/admin" not in paused.html
    assert "Everyone watching it (2)" in admin.text
    assert warning.subject.startswith("GiftGoblin: Price checks are failing")
    assert paused.subject.startswith("GiftGoblin: Price watching paused")


def test_a_checker_outage_never_counts_pauses_or_emails_anyone(db_session, tasks_module, sent, monkeypatch):
    owner = create_user(db_session, "owner@example.com", "owner")
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    item = make_item(db_session, owner, watchers=[owner])
    outages = [
        {"_method": "failed", "_tried": ["curl_cffi"], "_unavailable": ["browserless_cloud"]},
        {"_method": "byparr", "title": "Kettle", "_unavailable": ["browserless_cloud"]},
    ]
    for _ in range(10):
        for result in outages:
            monkeypatch.setattr(tasks_module, "_run_scraping_tiers", lambda url, job_id=None, result=result, **kw: result)
            tasks_module.scrape_item_price.run(item.id, item.url)

    item = reload(db_session, item)
    assert item.price_fail_count == 0
    assert item.price_paused_at is None
    assert item.price_warned_at is None
    assert item.scraping_error == price_health.reason_label("checker_unavailable")
    assert sent == []
    assert admin.id
