import os
import re

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.app_settings import AppSettings


DEFAULT_OAUTH_PROVIDER_NAME = "SSO"

BROWSERLESS_CLOUD_DEFAULT_URL = "https://production-sfo.browserless.io"

# Registry of fetch-tier service URLs that can be set either via environment
# variable (worker/docker-compose) or, when unset, via this admin panel.
#
# "group" ties a URL entry to its optional secret entry so the admin panel can offer a
# single "Test" button per service (see FETCH_TIER_TEST_GROUPS / test_fetch_tier_connection).
# "kind" is "url" (gets the Test button), "text" or "select". A select lists its "options";
# a text entry may carry a "pattern" that saved values must match. "default" is what the
# worker uses when the field is left blank, shown as the admin panel placeholder.
FETCH_TIER_SETTINGS = (
    {
        "key": "byparr_url",
        "env_var": "BYPARR_URL",
        "label": "Byparr / Trawl URL",
        "help": "FlareSolverr-compatible endpoint (Byparr or Trawl) used as a bot-protection fetch tier.",
        "group": "byparr",
        "kind": "url",
    },
    {
        "key": "browserless_url",
        "env_var": "BROWSERLESS_URL",
        "label": "Browserless URL",
        "help": "Self-hosted Browserless instance used for plain headless-browser rendering. For the hosted service use Browserless Cloud below.",
        "group": "browserless",
        "kind": "url",
    },
    {
        "key": "browserless_token",
        "env_var": "BROWSERLESS_TOKEN",
        "label": "Browserless Token",
        "help": "API token for the Browserless instance above (leave blank if it has no token).",
        "secret": True,
        "group": "browserless",
        "kind": "text",
    },
    {
        "key": "firecrawl_url",
        "env_var": "FIRECRAWL_URL",
        "label": "Firecrawl URL",
        "help": "Self-hosted Firecrawl origin used for ordinary page rendering and product metadata extraction (v2 API).",
        "group": "firecrawl",
        "kind": "url",
    },
    {
        "key": "firecrawl_api_key",
        "env_var": "FIRECRAWL_API_KEY",
        "label": "Firecrawl API Key",
        "help": "API key for the Firecrawl instance above (leave blank if USE_DB_AUTHENTICATION is disabled).",
        "secret": True,
        "group": "firecrawl",
        "kind": "text",
    },
    {
        "key": "browserless_cloud_url",
        "env_var": "BROWSERLESS_CLOUD_URL",
        "label": "Browserless Cloud URL",
        "help": "Hosted browserless.io region endpoint. Leave blank to use the default (San Francisco); use https://production-lon.browserless.io for London.",
        "group": "browserless_cloud",
        "kind": "url",
        "default": BROWSERLESS_CLOUD_DEFAULT_URL,
    },
    {
        "key": "browserless_cloud_token",
        "env_var": "BROWSERLESS_CLOUD_TOKEN",
        "label": "Browserless Cloud Token",
        "help": "API token from your browserless.io account. The Browserless Cloud tier only runs when a token is set.",
        "secret": True,
        "group": "browserless_cloud",
        "kind": "text",
    },
    {
        "key": "browserless_cloud_proxy",
        "env_var": "BROWSERLESS_CLOUD_PROXY",
        "label": "Browserless Cloud Proxy",
        "help": "Route page loads through Browserless's built-in proxy. Residential traffic is billed per MB, so leave it off unless a site blocks plain rendering.",
        "group": "browserless_cloud",
        "kind": "select",
        "options": [
            {"value": "", "label": "No proxy"},
            {"value": "residential", "label": "Residential"},
            {"value": "datacenter", "label": "Datacenter"},
        ],
    },
    {
        "key": "browserless_cloud_proxy_country",
        "env_var": "BROWSERLESS_CLOUD_PROXY_COUNTRY",
        "label": "Browserless Cloud Proxy Country",
        "help": "Two-letter country code for the proxy exit, for example nz. Only used when a proxy is selected.",
        "group": "browserless_cloud",
        "kind": "text",
        "pattern": r"^[A-Za-z]{2}$",
        "pattern_message": "Use a two-letter country code, for example nz.",
    },
    {
        "key": "browserless_cloud_mode",
        "env_var": "BROWSERLESS_CLOUD_MODE",
        "label": "Browserless Cloud Mode",
        "help": "Content renders the page. Unblock uses Browserless's bot-detection bypass. Browser session drives a real browser and solves DataDome if needed. Use it with the residential proxy and a country near the shop.",
        "group": "browserless_cloud",
        "kind": "select",
        "options": [
            {"value": "", "label": "Content (default)"},
            {"value": "content", "label": "Content"},
            {"value": "unblock", "label": "Unblock"},
            {"value": "browserql", "label": "Browser session (DataDome solver)"},
        ],
    },
    {
        "key": "browserless_cloud_monthly_limit",
        "env_var": "BROWSERLESS_CLOUD_MONTHLY_LIMIT",
        "label": "Browserless Cloud Monthly Fetch Limit",
        "help": "Stop using Browserless Cloud after this many fetches in a calendar month, so a plan with a fixed number of units never runs out mid-month. Leave blank for no limit. A free plan has 1,000 units a month and one fetch can use several, so start low.",
        "group": "browserless_cloud",
        "kind": "text",
        "pattern": r"^[0-9]{1,6}$",
        "pattern_message": "Use a whole number, for example 100.",
    },
)

# For each testable group: which registry key holds the URL, and which (if any) holds
# the paired secret. Used to validate a test request's group/url/secret combination.
FETCH_TIER_TEST_GROUPS = {
    "byparr": {"url_key": "byparr_url", "secret_key": None},
    "browserless": {"url_key": "browserless_url", "secret_key": "browserless_token"},
    "browserless_cloud": {"url_key": "browserless_cloud_url", "secret_key": "browserless_cloud_token"},
    "firecrawl": {"url_key": "firecrawl_url", "secret_key": "firecrawl_api_key"},
}

# The escalation order the worker tries after the (always-first, unconditional) Shopify
# JSON shortcut. Keys here are what worker/tasks.py's _run_scraping_tiers matches on — keep
# in sync with that module's _TIER_RUNNERS. "curl_cffi" has no URL/secret of its own (it's a
# built-in fingerprint-impersonation request, not an external service) so it has no entry in
# FETCH_TIER_SETTINGS, but it's still a reorderable step in the pipeline.
FETCH_TIER_ORDER_DEFAULT = ("curl_cffi", "byparr", "browserless", "firecrawl", "browserless_cloud")

FETCH_TIER_ORDER_LABELS = {
    "curl_cffi": "curl_cffi (TLS fingerprint impersonation)",
    "byparr": "Byparr / Trawl",
    "browserless": "Browserless (self-hosted)",
    "firecrawl": "Firecrawl",
    "browserless_cloud": "Browserless Cloud (browserless.io)",
}


def get_fetch_tier_order(db: Session) -> list:
    """Return the configured fetch-tier escalation order, validated and complete.

    Falls back to FETCH_TIER_ORDER_DEFAULT when unset. A stored value with unknown keys
    (e.g. from a rolled-back app version) drops them; one missing a known key appends it
    at the end, so every valid tier is always tried even if it's not in the saved order.
    """
    app_settings = get_or_create_app_settings(db)
    stored = (app_settings.fetch_tier_order or "").strip()
    if not stored:
        return list(FETCH_TIER_ORDER_DEFAULT)

    seen = set()
    order = []
    for key in stored.split(","):
        key = key.strip()
        if key in FETCH_TIER_ORDER_DEFAULT and key not in seen:
            order.append(key)
            seen.add(key)
    for key in FETCH_TIER_ORDER_DEFAULT:
        if key not in seen:
            order.append(key)
            seen.add(key)
    return order


def resolve_fetch_tier_test_target(db: Session, group: str, submitted_url: str, submitted_secret: str | None) -> tuple:
    """Resolve the actual URL/secret to test for a fetch-tier group.

    Env-locked fields are resolved from the environment — the client never sees a locked
    secret's real value, and locked fields are disabled in the UI anyway. URL fields use
    whatever was submitted, since the point of testing before saving is to check the value
    currently in the form. Secrets are never round-tripped to the client once saved (see
    serialize_fetch_settings), so a blank submitted secret falls back to the persisted
    value instead of testing with no secret at all — otherwise testing an already-saved,
    unedited secret would falsely report an auth failure.
    """
    mapping = FETCH_TIER_TEST_GROUPS.get(group)
    if not mapping:
        return (submitted_url or "").strip(), submitted_secret

    def _env_value(key: str | None) -> str:
        if not key:
            return ""
        entry = next((e for e in FETCH_TIER_SETTINGS if e["key"] == key), None)
        return os.environ.get(entry["env_var"], "").strip() if entry else ""

    url = _env_value(mapping["url_key"]) or (submitted_url or "").strip()
    if not url:
        url = next((e.get("default", "") for e in FETCH_TIER_SETTINGS if e["key"] == mapping["url_key"]), "")

    secret_key = mapping["secret_key"]
    env_secret = _env_value(secret_key)
    if env_secret:
        secret = env_secret
    elif submitted_secret:
        secret = submitted_secret
    elif secret_key:
        app_settings = get_or_create_app_settings(db)
        secret = getattr(app_settings, secret_key, None) or None
    else:
        secret = None

    return url, secret


def validate_fetch_setting_value(entry: dict, value: str | None) -> str | None:
    """Return an error message when value is not acceptable for this registry entry, else None.

    Blank is always acceptable: it clears the field, so the worker falls back to its default.
    """
    if not value:
        return None
    options = entry.get("options")
    if options and value not in {o["value"] for o in options}:
        return f"{entry['label']}: choose one of the listed options."
    pattern = entry.get("pattern")
    if pattern and not re.fullmatch(pattern, value):
        return f"{entry['label']}: {entry.get('pattern_message', 'invalid value.')}"
    return None


def get_browserless_cloud_limit(db: Session) -> int:
    """Monthly fetch limit for Browserless Cloud: the environment wins, then the admin panel. 0 means none."""
    from app.core.tier_health import parse_limit

    env_value = os.environ.get("BROWSERLESS_CLOUD_MONTHLY_LIMIT", "").strip()
    if env_value:
        return parse_limit(env_value)
    return parse_limit(get_or_create_app_settings(db).browserless_cloud_monthly_limit)


def browserless_cloud_configured(db: Session) -> bool:
    if os.environ.get("BROWSERLESS_CLOUD_TOKEN", "").strip():
        return True
    return bool(get_or_create_app_settings(db).browserless_cloud_token)


def get_or_create_app_settings(db: Session) -> AppSettings:
    app_settings = db.query(AppSettings).filter(AppSettings.id == 1).first()
    if app_settings:
        return app_settings

    app_settings = AppSettings(
        id=1,
        local_login_enabled=True,
        oauth_login_enabled=False,
        oauth_provider_name=DEFAULT_OAUTH_PROVIDER_NAME,
        allow_public_registration=True,
    )
    db.add(app_settings)
    db.commit()
    db.refresh(app_settings)
    return app_settings


def serialize_public_auth_config(db: Session) -> dict:
    from app.core.managed_settings import get_oauth_config

    app_settings = get_or_create_app_settings(db)
    oauth = get_oauth_config(db)
    oauth_configured = oauth.enabled

    return {
        "local_login_enabled": app_settings.local_login_enabled,
        "oauth_login_enabled": oauth_configured and app_settings.oauth_login_enabled,
        "oauth_configured": oauth_configured,
        "oauth_provider_name": app_settings.oauth_provider_name or DEFAULT_OAUTH_PROVIDER_NAME,
        "allow_public_registration": app_settings.allow_public_registration and app_settings.local_login_enabled,
        "oauth_end_session_url": oauth.end_session_url,
    }


def serialize_fetch_settings(db: Session) -> list:
    """Return each fetch-tier service URL, whether it's locked by an env var, and its effective value.

    Secret entries (API tokens/keys) never return their actual value — only whether one is
    set — so admin settings responses, logs, or DB dumps of this endpoint's output can't leak them.
    """
    app_settings = get_or_create_app_settings(db)
    result = []
    for entry in FETCH_TIER_SETTINGS:
        secret = bool(entry.get("secret", False))
        env_value = os.environ.get(entry["env_var"], "").strip()
        locked = bool(env_value)
        admin_value = getattr(app_settings, entry["key"]) or ""
        is_set = bool(env_value or admin_value)

        result.append({
            "key": entry["key"],
            "env_var": entry["env_var"],
            "label": entry["label"],
            "help": entry["help"],
            "secret": secret,
            "group": entry.get("group"),
            "kind": entry.get("kind", "text"),
            "options": entry.get("options"),
            "default_value": entry.get("default"),
            "locked": locked,
            "is_set": is_set,
            "env_value": None if secret else (env_value if locked else None),
            "admin_value": "" if secret else admin_value,
            "effective_value": None if secret else (env_value or admin_value or None),
        })
    return result


def serialize_fetch_tier_order(db: Session) -> dict:
    """Return the current fetch-tier escalation order plus the full set of valid tier keys/labels,
    so the admin UI can render every tier (in order) without hardcoding the list itself."""
    return {
        "order": get_fetch_tier_order(db),
        "available": [
            {"key": key, "label": FETCH_TIER_ORDER_LABELS[key]}
            for key in FETCH_TIER_ORDER_DEFAULT
        ],
    }


def set_fetch_tier_order(db: Session, order: list) -> dict:
    """Validate and persist a new fetch-tier order (admin panel only — no env-var override).

    Silently drops unknown keys and duplicates, and appends any missing known tier at the end,
    so the stored value always covers every tier the worker knows how to run.
    """
    seen = set()
    cleaned = []
    for key in order:
        key = (key or "").strip()
        if key in FETCH_TIER_ORDER_DEFAULT and key not in seen:
            cleaned.append(key)
            seen.add(key)
    for key in FETCH_TIER_ORDER_DEFAULT:
        if key not in seen:
            cleaned.append(key)
            seen.add(key)

    app_settings = get_or_create_app_settings(db)
    app_settings.fetch_tier_order = ",".join(cleaned)
    db.add(app_settings)
    db.commit()

    return serialize_fetch_tier_order(db)


def serialize_admin_auth_settings(db: Session) -> dict:
    from app.core.managed_settings import get_oauth_config

    app_settings = get_or_create_app_settings(db)
    oauth_configured = get_oauth_config(db).enabled

    return {
        "local_login_enabled": app_settings.local_login_enabled,
        "oauth_login_enabled": app_settings.oauth_login_enabled,
        "oauth_configured": oauth_configured,
        "oauth_provider_name": app_settings.oauth_provider_name or DEFAULT_OAUTH_PROVIDER_NAME,
        "allow_public_registration": app_settings.allow_public_registration,
    }
