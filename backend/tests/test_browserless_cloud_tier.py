import asyncio

import pytest

from app.core import fetch_tier_check
from app.core.app_settings import (
    FETCH_TIER_ORDER_DEFAULT,
    FETCH_TIER_SETTINGS,
    FETCH_TIER_TEST_GROUPS,
    get_fetch_tier_order,
    resolve_fetch_tier_test_target,
    validate_fetch_setting_value,
)
from app.models.app_settings import AppSettings

from .conftest import auth_headers, create_user

CLOUD_ENV = (
    "BROWSERLESS_CLOUD_URL",
    "BROWSERLESS_CLOUD_TOKEN",
    "BROWSERLESS_CLOUD_PROXY",
    "BROWSERLESS_CLOUD_PROXY_COUNTRY",
    "BROWSERLESS_CLOUD_MODE",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in CLOUD_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def admin(db_session):
    return create_user(db_session, "admin@example.com", "admin", is_admin=True)


def _entry(key):
    return next(e for e in FETCH_TIER_SETTINGS if e["key"] == key)


def test_cloud_tier_is_last_in_default_order():
    assert FETCH_TIER_ORDER_DEFAULT[-1] == "browserless_cloud"


def test_existing_saved_order_gets_cloud_tier_appended(db_session):
    db_session.add(AppSettings(id=1, fetch_tier_order="curl_cffi,byparr,firecrawl,browserless"))
    db_session.commit()
    assert get_fetch_tier_order(db_session) == [
        "curl_cffi", "byparr", "firecrawl", "browserless", "browserless_cloud",
    ]


def test_proxy_country_must_be_two_letters():
    entry = _entry("browserless_cloud_proxy_country")
    assert validate_fetch_setting_value(entry, "nz") is None
    assert validate_fetch_setting_value(entry, "") is None
    assert validate_fetch_setting_value(entry, "new zealand") is not None


def test_select_values_are_restricted_to_options():
    proxy = _entry("browserless_cloud_proxy")
    assert validate_fetch_setting_value(proxy, "residential") is None
    assert validate_fetch_setting_value(proxy, "tor") is not None
    mode = _entry("browserless_cloud_mode")
    assert validate_fetch_setting_value(mode, "unblock") is None
    assert validate_fetch_setting_value(mode, "stealth") is not None


def test_test_target_falls_back_to_default_url(db_session):
    url, secret = resolve_fetch_tier_test_target(db_session, "browserless_cloud", "", None)
    assert url == "https://production-sfo.browserless.io"
    assert secret is None


def test_test_target_prefers_env_token(db_session, monkeypatch):
    monkeypatch.setenv("BROWSERLESS_CLOUD_TOKEN", "env-token")
    _, secret = resolve_fetch_tier_test_target(db_session, "browserless_cloud", "", "typed")
    assert secret == "env-token"


def test_tester_is_registered_and_requires_token():
    assert "browserless_cloud" in FETCH_TIER_TEST_GROUPS
    result = asyncio.run(
        fetch_tier_check.check_fetch_tier_connection("browserless_cloud", "https://production-sfo.browserless.io", None)
    )
    assert result["ok"] is False


def test_settings_api_exposes_new_fields_without_secret(client, db_session, admin):
    headers = auth_headers(admin)
    resp = client.put(
        "/api/admin/settings/fetch",
        data={"browserless_cloud_token": "super-secret", "browserless_cloud_proxy": "residential"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = client.get("/api/admin/settings/fetch", headers=headers).json()
    by_key = {s["key"]: s for s in body}
    assert by_key["browserless_cloud_proxy"]["kind"] == "select"
    assert by_key["browserless_cloud_proxy"]["admin_value"] == "residential"
    assert by_key["browserless_cloud_token"]["is_set"] is True
    assert by_key["browserless_cloud_token"]["admin_value"] == ""
    assert "super-secret" not in resp.text + str(body)


def test_settings_api_rejects_invalid_proxy_country(client, db_session, admin):
    headers = auth_headers(admin)
    resp = client.put(
        "/api/admin/settings/fetch",
        data={"browserless_cloud_proxy_country": "zzz"},
        headers=headers,
    )
    assert resp.status_code == 400


def test_stats_include_activity_counts(client, db_session, admin):
    headers = auth_headers(admin)
    stats = client.get("/api/admin/stats", headers=headers).json()
    for key in ("total_groups", "secret_santa_events", "active_reservations"):
        assert stats[key] == 0


def test_worker_error_categories_include_backup():
    from app.api.admin import WORKER_ERROR_CATEGORIES
    assert "backup" in WORKER_ERROR_CATEGORIES
