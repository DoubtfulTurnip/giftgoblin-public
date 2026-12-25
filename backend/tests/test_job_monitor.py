import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))
import job_monitor  # noqa: E402


def test_unexpected_errors_never_reach_the_scheduler():
    job_monitor.observe(lambda: 1 / 0)


def test_scheduler_tick_survives_a_broken_reporter(monkeypatch):
    scheduler = job_monitor.MonitoredScheduler.__new__(job_monitor.MonitoredScheduler)
    scheduler.last_seen = 0.0
    scheduler.app = MagicMock()
    scheduler.app.conf.beat_schedule = {"x": {}}
    broken = SimpleNamespace(task="t", last_run_at=None, schedule=None)
    monkeypatch.setattr(job_monitor.MonitoredScheduler, "schedule", {"x": broken})
    monkeypatch.setattr(job_monitor.PersistentScheduler, "tick", lambda self, *a, **k: 5)
    assert scheduler.tick() == 5


def test_manual_price_recheck_requires_admin_and_queues_once(client, db_session, monkeypatch):
    from app.api import background_jobs
    from app.models.wishlist import Item
    from tests.conftest import auth_headers, create_user, create_wishlist

    owner = create_user(db_session, "owner@example.test", "owner")
    admin = create_user(db_session, "admin@example.test", "admin", is_admin=True)
    wishlist = create_wishlist(db_session, owner.id)
    item = Item(title="Fixture gift", wishlist_id=wishlist.id, owner_id=owner.id,
                url="https://example.com/gift")
    db_session.add(item)
    db_session.commit()
    redis = background_jobs.connection()
    key = background_jobs.PREFIX + f"manual-price-request:{item.id}"
    summary = background_jobs.PREFIX + background_jobs.MANUAL_PRICE
    redis.delete(key, summary)
    send = MagicMock()
    monkeypatch.setattr(background_jobs._celery_app, "send_task", send)
    endpoint = f"/api/admin/jobs/price-recheck/{item.id}"
    try:
        assert client.post(endpoint, headers=auth_headers(owner)).status_code == 403
        queued = client.post(endpoint, headers=auth_headers(admin))
        assert queued.status_code == 202, queued.text
        run_id = queued.json()["job_id"]
        assert client.post(endpoint, headers=auth_headers(admin)).status_code == 409
        send.assert_called_once_with(
            "tasks.scrape_item_price", args=[item.id, item.url, False],
            headers={"gg_manual_price": True}, task_id=run_id, expires=300, retry=False,
        )

        started_at = job_monitor.time.time()
        job_monitor.record(redis, job_monitor.MANUAL_PRICE, run_id, "running", now=started_at)
        job_monitor.record(redis, job_monitor.MANUAL_PRICE, run_id, "completed", now=started_at + 2)
        snapshot = client.get("/api/admin/jobs", headers=auth_headers(admin)).json()
        assert snapshot["manual_price"]["status"] == "completed"
        assert snapshot["manual_price"]["duration"] == 2
    finally:
        run_id = redis.get(key)
        if run_id:
            redis.delete(background_jobs.PREFIX + "run:" + run_id)
        redis.delete(key, summary)
