import os
import sys
import time
import urllib.request

import pytest

from app.core import price_health, tier_health

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "worker"))

TIER = "browserless_cloud"


class FakeRedis:
    store: dict = {}
    expiry: dict = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _live(self, key):
        exp = self.expiry.get(key)
        if exp is not None and exp <= time.time():
            self.store.pop(key, None)
            self.expiry.pop(key, None)
        return key in self.store

    def transaction(self, callback, *keys, value_from_callable=False):
        return callback(self)

    def multi(self):
        pass

    def get(self, key):
        return self.store[key] if self._live(key) else None

    def set(self, key, value, nx=False, ex=None):
        if nx and self._live(key):
            return None
        self.store[key] = str(value)
        if ex:
            self.expiry[key] = time.time() + ex
        else:
            self.expiry.pop(key, None)
        return True

    def incr(self, key):
        self._live(key)
        self.store[key] = str(int(self.store.get(key, 0)) + 1)
        return int(self.store[key])

    def expire(self, key, seconds):
        self.expiry[key] = time.time() + seconds

    def exists(self, key):
        return 1 if self._live(key) else 0

    def ttl(self, key):
        return int(self.expiry[key] - time.time()) if self._live(key) and key in self.expiry else -1

    def delete(self, *keys):
        for k in keys:
            self.store.pop(k, None)
            self.expiry.pop(k, None)


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    FakeRedis.store = {}
    FakeRedis.expiry = {}
    monkeypatch.setattr(tier_health, "_client", lambda: FakeRedis())


def test_trip_pauses_and_reports_new_pause_once():
    assert tier_health.trip(TIER, "Browserless Cloud", 402) is True
    assert tier_health.trip(TIER, "Browserless Cloud", 402) is False
    down = tier_health.unavailable_for(TIER)
    assert down["status"] == 402
    assert down["resume_at"] > time.time() + 5 * 3600


def test_busy_cooldown_doubles_and_is_capped():
    assert tier_health.cooldown_seconds(429, 1) == tier_health.SHORT_COOLDOWN_SECONDS
    assert tier_health.cooldown_seconds(429, 2) == tier_health.SHORT_COOLDOWN_SECONDS * 2
    assert tier_health.cooldown_seconds(429, 20) == tier_health.MAX_COOLDOWN_SECONDS
    assert tier_health.cooldown_seconds(401, 1) == tier_health.LONG_COOLDOWN_SECONDS


def test_recovery_ignores_older_in_flight_request():
    started_at = time.time() - 1
    tier_health.trip(TIER, "Browserless Cloud", 429)
    assert tier_health.recover(TIER, started_at) is False
    assert tier_health.unavailable_for(TIER) is not None
    assert tier_health.recover(TIER, time.time() + 1) is True
    assert tier_health.unavailable_for(TIER) is None
    assert tier_health.recover(TIER, time.time() + 1) is False


def test_retry_preserves_legacy_notice_without_an_expiry():
    key = tier_health._key(TIER, "notice")
    FakeRedis().set(key, "1", ex=60)
    assert tier_health.trip(TIER, "Browserless Cloud", 401) is False
    assert FakeRedis().ttl(key) == -1


def test_monthly_limit():
    assert tier_health.limit_reached(TIER, 0) is False
    for _ in range(3):
        tier_health.record_call(TIER)
    assert tier_health.limit_reached(TIER, 3) is True
    assert tier_health.limit_reached(TIER, 4) is False
    st = tier_health.status(TIER, 3)
    assert st["state"] == "limit_reached" and st["calls_this_month"] == 3 and st["monthly_limit"] == 3


def test_status_paused_beats_limit():
    tier_health.trip(TIER, "Browserless Cloud", 403)
    assert tier_health.status(TIER, 0)["state"] == "paused"


def test_claim_notice_once():
    assert tier_health.claim_notice(TIER, "limit_noted") is True
    assert tier_health.claim_notice(TIER, "limit_noted") is False


def test_parse_limit():
    assert tier_health.parse_limit("100") == 100
    assert tier_health.parse_limit("") == 0
    assert tier_health.parse_limit("abc") == 0
    assert tier_health.parse_limit(None) == 0


@pytest.mark.parametrize("code", [401, 402, 403, 429])
def test_unavailable_statuses(code):
    assert tier_health.is_unavailable_status(code)


@pytest.mark.parametrize("code", [200, 404, 500])
def test_other_statuses_are_not_unavailable(code):
    assert not tier_health.is_unavailable_status(code)


def test_checker_unavailable_classification():
    assert price_health.classify_failure({"_unavailable": [TIER]}) == "checker_unavailable"
    assert price_health.counts_against_item("checker_unavailable") is False
    assert price_health.counts_against_item("no_price") is True


@pytest.fixture
def tasks_module(monkeypatch):
    import tasks
    return tasks


def _http_error(code):
    import io
    import urllib.error
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(b"quota"))


@pytest.mark.parametrize("code", [401, 402, 403, 429])
def test_rest_raises_tier_unavailable(tasks_module, monkeypatch, code):
    def boom(*a, **k):
        raise _http_error(code)
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(tier_health.TierUnavailable) as exc:
        tasks_module.scrape_metadata_with_browserless(
            "https://shop.example/p", "https://prod.browserless.io", "tok", label="Browserless Cloud")
    assert exc.value.status == code


def test_cloud_tier_skipped_while_paused(tasks_module, monkeypatch):
    monkeypatch.setenv("BROWSERLESS_CLOUD_TOKEN", "tok")
    monkeypatch.delenv("BROWSERLESS_CLOUD_MONTHLY_LIMIT", raising=False)
    monkeypatch.setattr(tasks_module, "_resolve_browserless_cloud_config", lambda: {
        "token": "tok", "url": "u", "proxy": "", "proxy_country": "", "mode": "content", "limit": 0})
    called = []
    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless", lambda *a, **k: called.append(1) or {})
    tier_health.trip(TIER, "Browserless Cloud", 402)
    tasks_module._tier_outages.set([])
    assert tasks_module._run_tier_browserless_cloud("https://shop.example/p") is None
    assert called == []
    assert tasks_module._tier_outages.get() == [TIER]


def test_cloud_tier_notifies_on_outage_and_recovery_only(tasks_module, monkeypatch):
    monkeypatch.setattr(tasks_module, "_resolve_browserless_cloud_config", lambda: {
        "token": "tok", "url": "u", "proxy": "", "proxy_country": "", "mode": "content", "limit": 0})
    monkeypatch.setattr(tasks_module, "_log_error", lambda *a, **k: None)
    sent = []
    monkeypatch.setattr(tasks_module.notify_fetch_tier_unavailable, "delay", lambda *a: sent.append("paused"))
    monkeypatch.setattr(tasks_module.notify_fetch_tier_recovered, "delay", lambda *a: sent.append("recovered"))

    def refuse(*a, **k):
        raise tier_health.TierUnavailable("Browserless Cloud", 402, "plan used")
    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless", refuse)
    tasks_module._tier_outages.set([])
    assert tasks_module._run_tier_browserless_cloud("https://a.example") is None
    assert tier_health.unavailable_for(TIER) is not None
    # More than the old 24-hour notice window has passed, and the retry still fails.
    for key in FakeRedis.expiry:
        FakeRedis.expiry[key] -= 25 * 3600
    assert tasks_module._run_tier_browserless_cloud("https://b.example") is None
    assert sent == ["paused"]

    FakeRedis().delete(tier_health._key(TIER, "down"))

    def timeout(*a, **k):
        raise TimeoutError("Browserless timed out")

    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless", timeout)
    assert tasks_module._run_tier_browserless_cloud("https://b.example") is None
    assert sent == ["paused"]

    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless", lambda *a, **k: {})
    for _ in range(2):
        tasks_module._run_tier_browserless_cloud("https://b.example")
    assert sent == ["paused", "recovered"]

    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless", refuse)
    tasks_module._run_tier_browserless_cloud("https://b.example")
    assert sent == ["paused", "recovered", "paused"]


def test_cloud_tier_respects_monthly_limit(tasks_module, monkeypatch):
    monkeypatch.setattr(tasks_module, "_resolve_browserless_cloud_config", lambda: {
        "token": "tok", "url": "u", "proxy": "", "proxy_country": "", "mode": "content", "limit": 2})
    monkeypatch.setattr(tasks_module, "_log_error", lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(tasks_module, "scrape_metadata_with_browserless",
                        lambda *a, **k: calls.append(1) or {"title": "t"})
    tasks_module._tier_outages.set([])
    for _ in range(4):
        tasks_module._run_tier_browserless_cloud("https://a.example")
    assert len(calls) == 2
    assert tasks_module._tier_outages.get() == [TIER]

def test_fetch_tier_alerts_only_send_to_active_admin_mailboxes(tasks_module, monkeypatch):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE users (email TEXT, username TEXT, full_name TEXT, is_admin BOOLEAN, is_active BOOLEAN)"
        ))
        conn.execute(text(
            "INSERT INTO users VALUES "
            "('admin@example.com', 'admin', NULL, true, true), "
            "('ADMIN@example.com', 'second-admin', NULL, true, true), "
            "('user@example.com', 'user', NULL, false, true), "
            "('inactive@example.com', 'inactive', NULL, true, false)"
        ))

    monkeypatch.setattr(tasks_module, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(tasks_module, "_frontend_url", lambda: "https://giftgoblin.example")
    sent = []
    monkeypatch.setattr(tasks_module.send_email, "delay", lambda *args: sent.append(args))
    tier_health.trip(TIER, "Browserless Cloud", 401)

    tasks_module.notify_fetch_tier_unavailable(TIER, "Browserless Cloud", 401)
    tasks_module.notify_fetch_tier_recovered("Browserless Cloud")

    assert len(sent) == 2
    assert all(email.casefold() == "admin@example.com" for email, *_ in sent)
    assert "has been paused" in sent[0][1]
    assert "again again" not in sent[0][2]
    assert "is working again" in sent[1][1]
