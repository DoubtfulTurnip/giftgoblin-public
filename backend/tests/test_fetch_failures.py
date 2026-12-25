import json
import os
import time

import pytest
import redis

from app.api.admin import group_fetch_failures
from app.core import fetch_log

from .conftest import auth_headers, create_user

KEY = "gg:fetch_failures"


@pytest.fixture(autouse=True)
def clean_redis(monkeypatch):
    monkeypatch.setenv("REDIS_URL", os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    connection = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    connection.delete(KEY)
    yield connection
    connection.delete(KEY)


def entry(url, ts, reason="blocked", **extra):
    return {"url": url, "ts": ts, "reason": reason, "tried": ["curl_cffi", "byparr"], "detail": None, **extra}


def test_log_fetch_failure_records_entry(clean_redis):
    fetch_log.log_fetch_failure("https://shop.example/a", reason="timeout", tried=["byparr"], detail="slow",
                                source="price_check")
    raw = clean_redis.lrange(KEY, 0, -1)
    assert len(raw) == 1
    stored = json.loads(raw[0])
    assert stored["url"] == "https://shop.example/a"
    assert stored["reason"] == "timeout"
    assert stored["tried"] == ["byparr"]
    assert stored["source"] == "price_check"
    assert stored["ts"] <= time.time()


def test_log_fetch_failure_is_capped(clean_redis):
    for index in range(510):
        fetch_log.log_fetch_failure(f"https://shop.example/{index}", reason="blocked")
    assert clean_redis.llen(KEY) == 500


def test_group_fetch_failures_counts_per_url():
    now = time.time()
    result = group_fetch_failures([
        entry("https://a.example", now - 30, "blocked", source="price_check"),
        entry("https://a.example", now - 20, "no_price", source="product_details"),
        entry("https://a.example", now - 10, "blocked", source="price_check"),
        entry("https://b.example", now - 5, "timeout"),
    ])
    assert result["total"] == 4
    assert result["urls"] == 2
    first, second = result["items"]
    assert first["url"] == "https://a.example"
    assert first["failures"] == 3
    assert first["reason_code"] == "blocked"
    assert first["sources"] == ["price_check", "product_details"]
    assert first["reason"] and first["reason_help"]
    assert [row["reason_code"] for row in first["history"]] == ["blocked", "no_price", "blocked"]
    assert first["history"][0]["ts"] > first["history"][-1]["ts"]
    assert second["url"] == "https://b.example"
    assert second["failures"] == 1


def test_group_fetch_failures_orders_by_count_then_recency():
    now = time.time()
    result = group_fetch_failures([
        entry("https://old.example", now - 50),
        entry("https://new.example", now - 5),
        entry("https://busy.example", now - 40),
        entry("https://busy.example", now - 30),
    ])
    assert [row["url"] for row in result["items"]] == ["https://busy.example", "https://new.example", "https://old.example"]


def test_group_fetch_failures_limits_history():
    now = time.time()
    result = group_fetch_failures([entry("https://a.example", now - index) for index in range(25)])
    assert result["items"][0]["failures"] == 25
    assert len(result["items"][0]["history"]) == 10


def test_group_fetch_failures_empty():
    assert group_fetch_failures([]) == {"total": 0, "urls": 0, "items": []}


def test_endpoints_require_admin(client, db_session):
    user = create_user(db_session, "plain@example.com", "plain")
    assert client.get("/api/admin/fetch-failures").status_code in (401, 403)
    assert client.get("/api/admin/fetch-failures", headers=auth_headers(user)).status_code == 403
    assert client.delete("/api/admin/fetch-failures", headers=auth_headers(user)).status_code == 403


def test_get_and_clear(client, db_session, clean_redis):
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    headers = auth_headers(admin)
    empty = client.get("/api/admin/fetch-failures", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"total": 0, "urls": 0, "items": []}

    fetch_log.log_fetch_failure("https://shop.example/a", reason="page_gone", tried=["curl_cffi"], source="price_check")
    fetch_log.log_fetch_failure("https://shop.example/a", reason="page_gone", tried=["curl_cffi"], source="price_check")
    body = client.get("/api/admin/fetch-failures", headers=headers).json()
    assert body["total"] == 2
    assert body["items"][0]["failures"] == 2
    assert body["items"][0]["reason_code"] == "page_gone"

    assert client.delete("/api/admin/fetch-failures", headers=headers).status_code == 200
    assert client.get("/api/admin/fetch-failures", headers=headers).json()["total"] == 0
