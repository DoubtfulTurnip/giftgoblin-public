import json
import time

import redis

from app.api import items as items_api

from .conftest import auth_headers, create_user


def _redis():
    return redis.from_url("redis://localhost:6379/0", decode_responses=True)


def test_queue_failure_returns_503_and_is_logged(client, db_session, monkeypatch):
    user = create_user(db_session, "u@example.com", "user")
    r = _redis()
    r.delete("gg:errors:fetch", "gg:fetch_log")

    def boom(*args, **kwargs):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(items_api._celery_app, "send_task", boom)
    monkeypatch.setattr(items_api, "_is_safe_url", lambda url: True)

    resp = client.post(
        "/api/items/fetch-url",
        json={"url": "https://www.mightyape.co.nz/mn/buy/example"},
        headers=auth_headers(user),
    )

    assert resp.status_code == 503
    assert "fill in the details manually" in resp.json()["detail"]
    error = json.loads(r.lrange("gg:errors:fetch", 0, 0)[0])
    assert error["msg"] == "Could not queue fetch job (RuntimeError)"
    assert error["url"].startswith("https://www.mightyape.co.nz")
    attempt = json.loads(r.lrange("gg:fetch_log", 0, 0)[0])
    assert attempt["method"] == "queue_failed" and attempt["success"] is False
    assert attempt["activity_id"] == error["activity_id"]
    assert attempt["source"] == error["source"] == "product_details"
    r.delete("gg:errors:fetch", "gg:fetch_log")


def test_kombu_redis_transport_connects():
    from kombu import Connection

    with Connection("redis://localhost:6379/0", connect_timeout=2) as connection:
        connection.ensure_connection(max_retries=0)
        assert connection.default_channel.client.ping() is True



def test_worker_fetch_activity_distinguishes_fallback_success_and_timeout(monkeypatch):
    import tasks
    from celery.exceptions import SoftTimeLimitExceeded

    url = "https://example.com/product"
    r = _redis()
    r.delete("gg:errors:fetch", "gg:fetch_log")

    def succeeded_after_fallback(url, job_id=None, **kwargs):
        tasks._log_error("fetch", "First fetcher failed", url=url, stage="fetcher")
        return {"_method": "byparr"}

    monkeypatch.setattr(tasks, "_run_scraping_tiers", succeeded_after_fallback)
    try:
        assert tasks.fetch_item_metadata.run(url) == {"_method": "byparr"}
        attempt = json.loads(r.lindex("gg:fetch_log", 0))
        issue = json.loads(r.lindex("gg:errors:fetch", 0))
        assert attempt["success"] and issue["stage"] == "fetcher"
        assert attempt["activity_id"] == issue["activity_id"]

        def timeout(url, job_id=None, **kwargs):
            raise SoftTimeLimitExceeded()

        monkeypatch.setattr(tasks, "_run_scraping_tiers", timeout)
        assert tasks.fetch_item_metadata.run(url)["_error"] == "soft_time_limit"
        timed_out = json.loads(r.lindex("gg:fetch_log", 0))
        issue = json.loads(r.lindex("gg:errors:fetch", 0))
        assert not timed_out["success"]
        assert timed_out["activity_id"] == issue["activity_id"] != attempt["activity_id"]
        assert issue["stage"] == "final"
    finally:
        r.delete("gg:errors:fetch", "gg:fetch_log")


def test_activity_does_not_return_old_rows_from_busy_log():
    from app.core.fetch_log import RETENTION_SECONDS, recent_activity

    now = time.time()
    fresh = {"ts": now, "url": "https://example.com/new"}
    old = {"ts": now - RETENTION_SECONDS - 10, "url": "https://example.com/old"}
    assert recent_activity([json.dumps(fresh), json.dumps(old)]) == [fresh]


def test_price_check_logs_missing_price_with_the_returning_fetcher(monkeypatch):
    from unittest.mock import MagicMock

    import tasks

    url = "https://example.com/product"
    r = _redis()
    r.delete("gg:errors:price_watch", "gg:fetch_log")
    monkeypatch.setattr(tasks, "SessionLocal", MagicMock())
    monkeypatch.setattr(tasks, "_run_scraping_tiers", lambda url, job_id=None, **kwargs: {"_method": "byparr"})
    try:
        assert tasks.scrape_item_price.run(17, url)["error"] == "No price in scrape result"
        outcome = json.loads(r.lindex("gg:fetch_log", 0))
        issue = json.loads(r.lindex("gg:errors:price_watch", 0))
        assert outcome["source"] == "price_check"
        assert outcome["method"] == "byparr" and outcome["reason"] == "no_price"
        assert not outcome["success"]
        assert outcome["activity_id"] == issue["activity_id"]
    finally:
        r.delete("gg:errors:price_watch", "gg:fetch_log")


def test_fetch_failures_only_logged_when_every_tier_fails(monkeypatch):
    import tasks
    from celery.exceptions import SoftTimeLimitExceeded

    url = "https://example.com/product"
    r = _redis()
    r.delete("gg:fetch_failures", "gg:fetch_log", "gg:errors:fetch")
    try:
        monkeypatch.setattr(tasks, "_run_scraping_tiers", lambda url, job_id=None, **kwargs: {"_method": "byparr"})
        tasks.fetch_item_metadata.run(url)
        assert r.llen("gg:fetch_failures") == 0

        monkeypatch.setattr(tasks, "_run_scraping_tiers",
                            lambda url, job_id=None, **kwargs: {"_method": "failed", "_tried": ["curl_cffi", "byparr"]})
        tasks.fetch_item_metadata.run(url)
        failure = json.loads(r.lindex("gg:fetch_failures", 0))
        assert failure["url"] == url
        assert failure["tried"] == ["curl_cffi", "byparr"]
        assert failure["source"] == "product_details"
        assert r.llen("gg:fetch_failures") == 1

        def timeout(url, job_id=None, **kwargs):
            raise SoftTimeLimitExceeded()

        monkeypatch.setattr(tasks, "_run_scraping_tiers", timeout)
        tasks.fetch_item_metadata.run(url)
        assert json.loads(r.lindex("gg:fetch_failures", 0))["reason"] == "timeout"
        assert r.llen("gg:fetch_failures") == 2
    finally:
        r.delete("gg:fetch_failures", "gg:fetch_log", "gg:errors:fetch")


def test_price_check_missing_price_is_a_fetch_failure(monkeypatch):
    from unittest.mock import MagicMock

    import tasks

    url = "https://example.com/product"
    r = _redis()
    r.delete("gg:fetch_failures", "gg:fetch_log", "gg:errors:price_watch")
    monkeypatch.setattr(tasks, "SessionLocal", MagicMock())
    monkeypatch.setattr(tasks, "_run_scraping_tiers", lambda url, job_id=None, **kwargs: {"_method": "byparr"})
    try:
        tasks.scrape_item_price.run(17, url)
        failure = json.loads(r.lindex("gg:fetch_failures", 0))
        assert failure["reason"] == "no_price"
        assert failure["source"] == "price_check"
    finally:
        r.delete("gg:fetch_failures", "gg:fetch_log", "gg:errors:price_watch")
