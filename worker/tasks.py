import contextvars
import asyncio
import json
import os
import re
import time
import urllib.parse
from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded
from celery.schedules import crontab
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from bs4 import BeautifulSoup
from functools import wraps
from uuid import uuid4

from app.core import tier_health
from app.core.fetch_log import log_fetch_attempt, log_fetch_failure, log_worker_error
from app.core import price_health
import aiosmtplib
import redis as _redis_lib

_REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")


_fetch_context = contextvars.ContextVar("fetch_context", default={})


def _log_error(category: str, message: str, **ctx):
    context = _fetch_context.get() if category in ("fetch", "price_watch") else {}
    log_worker_error(category, message, **(context | ctx))


def _track_fetch(source):
    """Scope correlation to one worker execution, including Celery retries."""
    def decorate(fn):
        @wraps(fn)
        def tracked(*args, **kwargs):
            token = _fetch_context.set({"activity_id": uuid4().hex, "source": source})
            try:
                return fn(*args, **kwargs)
            finally:
                _fetch_context.reset(token)
        return tracked
    return decorate


def _frontend_url() -> str:
    return os.environ.get("FRONTEND_URL", "").strip()


_BOT_PROTECTION_SIGNATURES = (
    "cf-browser-verification",
    "cf-challenge",
    "challenge-platform",
    "cf_chl_opt",
    "just a moment...",
    "attention required! | cloudflare",
    "checking your browser before accessing",
    "enable javascript and cookies to continue",
    "verify you are human",
    "px-captcha",
    "captcha-delivery.com",
    "_incapsula_resource",
)


def _is_bot_protected(html: str, status_code: int) -> bool:
    """Return True if the response looks like a bot-protection page."""
    if status_code in (403, 429, 503):
        return True
    lh = html.lower()
    return any(sig in lh for sig in _BOT_PROTECTION_SIGNATURES)

# Celery configuration
app = Celery('tasks', broker=os.environ.get('REDIS_URL', 'redis://localhost:6379/0'))

import byparr_slots
from job_monitor import MonitoredScheduler

app.conf.update(
    beat_scheduler=MonitoredScheduler,
    result_backend=os.environ.get('REDIS_URL', 'redis://localhost:6379/0'),
    task_serializer='json',
    result_serializer='json',
    accept_content=['json'],
    timezone='UTC',
    enable_utc=True,
)

# Database setup
DATABASE_URL = os.environ.get('DATABASE_URL')
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _resolve_smtp_config() -> dict:
    """SMTP settings: each field's environment variable wins, otherwise the admin panel value.

    Uses the same resolution as the backend (app.core.managed_settings), so the two cannot
    drift. If the database is unreachable, falls back to environment values alone.
    """
    try:
        from app.core.managed_settings import get_smtp_config

        db = SessionLocal()
        try:
            cfg = get_smtp_config(db)
        finally:
            db.close()
        return {
            "host": cfg.host,
            "port": cfg.port,
            "user": cfg.user,
            "password": cfg.password,
            "from_email": cfg.from_email,
        }
    except Exception as exc:
        print(f"Could not load admin email settings, using environment only: {exc}")
        port = os.environ.get("SMTP_PORT", "").strip()
        return {
            "host": os.environ.get("SMTP_HOST", "").strip(),
            "port": int(port) if port.isdigit() else 587,
            "user": os.environ.get("SMTP_USER", "").strip(),
            "password": os.environ.get("SMTP_PASSWORD", "").strip(),
            "from_email": os.environ.get("SMTP_FROM_EMAIL", "").strip(),
        }


def _resolve_byparr_url() -> str:
    """BYPARR_URL env var takes precedence; otherwise use the admin-configured override."""
    env_value = os.environ.get("BYPARR_URL", "").strip().rstrip("/")
    if env_value:
        return env_value
    from sqlalchemy import text as _text
    try:
        db = SessionLocal()
        try:
            row = db.execute(_text("SELECT byparr_url FROM app_settings WHERE id = 1")).fetchone()
            return (row[0] or "").strip().rstrip("/") if row and row[0] else ""
        finally:
            db.close()
    except Exception:
        return ""


def _resolve_browserless_config() -> tuple[str, str | None]:
    """(url, token) for the Browserless tier.

    URL and token are resolved independently: env var wins for each, but a URL set via
    env with the token left to the admin panel (a realistic split config) still picks up
    the DB-stored token rather than silently sending an unauthenticated request.
    """
    env_url = os.environ.get("BROWSERLESS_URL", "").strip().rstrip("/")
    env_token = os.environ.get("BROWSERLESS_TOKEN", "").strip()

    db_url, db_token = "", None
    if not env_url or not env_token:
        from sqlalchemy import text as _text
        try:
            db = SessionLocal()
            try:
                row = db.execute(_text(
                    "SELECT browserless_url, browserless_token FROM app_settings WHERE id = 1"
                )).fetchone()
                if row:
                    db_url = (row[0] or "").strip().rstrip("/")
                    db_token = (row[1] or "").strip() or None
            finally:
                db.close()
        except Exception:
            pass

    return (env_url or db_url), (env_token or db_token or None)


_BROWSERLESS_CLOUD_DEFAULT_URL = "https://production-sfo.browserless.io"
_CLOUD_TIER = "browserless_cloud"

# (config key, environment variable, app_settings column). Env wins per field, like the other tiers.
_BROWSERLESS_CLOUD_FIELDS = (
    ("url", "BROWSERLESS_CLOUD_URL", "browserless_cloud_url"),
    ("token", "BROWSERLESS_CLOUD_TOKEN", "browserless_cloud_token"),
    ("proxy", "BROWSERLESS_CLOUD_PROXY", "browserless_cloud_proxy"),
    ("proxy_country", "BROWSERLESS_CLOUD_PROXY_COUNTRY", "browserless_cloud_proxy_country"),
    ("mode", "BROWSERLESS_CLOUD_MODE", "browserless_cloud_mode"),
    ("limit", "BROWSERLESS_CLOUD_MONTHLY_LIMIT", "browserless_cloud_monthly_limit"),
)


def _resolve_browserless_cloud_config() -> dict:
    """Settings for the Browserless Cloud tier (hosted browserless.io, optionally via its proxies).

    Each field resolves independently: the environment variable wins, then the admin-panel value.
    The tier only runs when a token is present. Invalid proxy, country or mode values fall back
    to "no proxy", "no country" and "content" rather than breaking the fetch.
    """
    values = {key: os.environ.get(env, "").strip() for key, env, _ in _BROWSERLESS_CLOUD_FIELDS}
    missing = [(key, column) for key, _, column in _BROWSERLESS_CLOUD_FIELDS if not values[key]]
    if missing:
        from sqlalchemy import text as _text
        try:
            db = SessionLocal()
            try:
                columns = ", ".join(column for _, column in missing)
                row = db.execute(_text(f"SELECT {columns} FROM app_settings WHERE id = 1")).fetchone()
                if row:
                    for (key, _), stored in zip(missing, row):
                        values[key] = (stored or "").strip()
            finally:
                db.close()
        except Exception:
            pass

    proxy = values["proxy"].lower()
    country = values["proxy_country"].lower()
    mode = values["mode"].lower()
    return {
        "url": (values["url"] or _BROWSERLESS_CLOUD_DEFAULT_URL).rstrip("/"),
        "token": values["token"] or None,
        "proxy": proxy if proxy in ("residential", "datacenter") else "",
        "proxy_country": country if re.fullmatch(r"[a-z]{2}", country) else "",
        "mode": mode if mode in ("content", "unblock", "browserql") else "content",
        "limit": tier_health.parse_limit(values["limit"]),
    }


def _resolve_firecrawl_config() -> tuple[str, str | None]:
    """(url, api_key) for the Firecrawl tier — same independent env/DB fallback as Browserless."""
    env_url = os.environ.get("FIRECRAWL_URL", "").strip().rstrip("/")
    env_key = os.environ.get("FIRECRAWL_API_KEY", "").strip()

    db_url, db_key = "", None
    if not env_url or not env_key:
        from sqlalchemy import text as _text
        try:
            db = SessionLocal()
            try:
                row = db.execute(_text(
                    "SELECT firecrawl_url, firecrawl_api_key FROM app_settings WHERE id = 1"
                )).fetchone()
                if row:
                    db_url = (row[0] or "").strip().rstrip("/")
                    db_key = (row[1] or "").strip() or None
            finally:
                db.close()
        except Exception:
            pass

    return (env_url or db_url), (env_key or db_key or None)


# The escalation order tried after the (always-first, unconditional) Shopify JSON shortcut.
# Keep in sync with backend/app/core/app_settings.py's FETCH_TIER_ORDER_DEFAULT — that module
# drives the admin panel's reordering UI, this one drives what the worker actually runs.
_FETCH_TIER_ORDER_DEFAULT = ("curl_cffi", "byparr", "browserless", "firecrawl", "browserless_cloud")


def _resolve_fetch_tier_order() -> list:
    """Fetch-tier escalation order configured via the admin panel.

    Falls back to _FETCH_TIER_ORDER_DEFAULT when unset, and always includes every known tier
    (appended at the end) even if the stored value is stale, partial, or from a rolled-back
    app version — so a tier is never silently skipped just because it's missing from storage.
    """
    from sqlalchemy import text as _text
    stored = ""
    try:
        db = SessionLocal()
        try:
            row = db.execute(_text("SELECT fetch_tier_order FROM app_settings WHERE id = 1")).fetchone()
            stored = (row[0] or "").strip() if row else ""
        finally:
            db.close()
    except Exception:
        stored = ""

    if not stored:
        return list(_FETCH_TIER_ORDER_DEFAULT)

    seen = set()
    order = []
    for key in stored.split(","):
        key = key.strip()
        if key in _FETCH_TIER_ORDER_DEFAULT and key not in seen:
            order.append(key)
            seen.add(key)
    for key in _FETCH_TIER_ORDER_DEFAULT:
        if key not in seen:
            order.append(key)
            seen.add(key)
    return order


BIRTHDAY_REMINDER_DAYS = 7

# Celery Beat Schedule
app.conf.beat_schedule = {
    'send-shopping-digests': {
        'task': 'tasks.flush_shopping_digests',
        'schedule': crontab(minute=15),  # Due at noon UTC; hourly retry without duplicate sends
    },
    'end-due-secret-santas': {
        'task': 'tasks.end_due_secret_santas',
        'schedule': crontab(minute='*/5'),
    },
    'check-prices-daily': {
        'task': 'tasks.check_all_item_prices',
        'schedule': crontab(hour=3, minute=0),  # Daily at 3 AM
    },
    'send-birthday-notifications': {
        'task': 'tasks.send_birthday_notifications',
        'schedule': crontab(hour=9, minute=0),  # Daily at 9 AM
    },
    'send-list-update-digest': {
        'task': 'tasks.send_list_update_digest',
        'schedule': crontab(hour=8, minute=0),  # Daily at 8 AM
    },
    'check-item-urls-monthly': {
        'task': 'tasks.check_item_urls',
        'schedule': crontab(hour=9, minute=0, day_of_month=15),  # 15th of the month, 9 AM
    },
    'send-birthday-setup-prompts': {
        'task': 'tasks.send_birthday_setup_prompts',
        'schedule': crontab(hour=10, minute=0, day_of_month=1),  # 1st of the month, 10 AM
    },
    'auto-backup': {
        'task': 'tasks.auto_backup',
        'schedule': crontab(hour=2, minute=0),  # Daily at 02:00 UTC — task skips based on schedule setting
    },
    'check-unwatch-item-prices-weekly': {
        'task': 'tasks.check_unwatch_item_prices',
        'schedule': crontab(hour=4, minute=0, day_of_week=1),  # Monday 04:00 UTC
    },
    'release-expired-reservations': {
        'task': 'tasks.release_expired_reservations',
        'schedule': crontab(minute=0),  # Hourly
    },
    'send-reservation-expiry-warnings': {
        'task': 'tasks.send_reservation_expiry_warnings',
        'schedule': crontab(minute=30),  # Hourly
    },
}


@app.task
def flush_shopping_digests():
    from app.services.email_digest import flush
    from app.core.mailer import send_email as deliver

    db = SessionLocal()
    try:
        return flush(db, deliver, _frontend_url())
    finally:
        db.close()


@app.task
def end_due_secret_santas():
    from app.services.santa import close_due_events

    db = SessionLocal()
    try:
        return {"ended": close_due_events(db)}
    finally:
        db.close()


@app.task
def auto_backup():
    """Daily scheduled task: create a database backup based on the configured backup_schedule."""
    from app.core import backup_store
    from sqlalchemy import text as _text

    db = SessionLocal()
    try:
        # Read backup_schedule via raw SQL — avoids any app-package import issues
        row = db.execute(_text("SELECT backup_schedule FROM app_settings WHERE id = 1")).fetchone()
        schedule = (row[0] if row else None) or "disabled"

        if schedule == "disabled":
            return {"skipped": True, "reason": "disabled"}

        today = datetime.utcnow()
        if schedule == "weekly" and today.weekday() != 0:   # 0 = Monday
            return {"skipped": True, "reason": "not Monday"}
        if schedule == "monthly" and today.day != 1:
            return {"skipped": True, "reason": "not 1st of month"}

        filename = backup_store.create("scheduled")
        return {"success": True, "file": filename, "schedule": schedule}

    except backup_store.BackupError as e:
        if e.status == 409:
            return {"skipped": True, "reason": str(e)}
        _log_error("backup", f"auto_backup error: {e}")
        return {"error": str(e)}
    except Exception as e:
        _log_error("backup", f"auto_backup failed ({type(e).__name__})")
        return {"error": "Scheduled backup failed."}
    finally:
        db.close()


def _price_watch_thresholds(db) -> tuple:
    from sqlalchemy import text as _text

    row = db.execute(_text("SELECT price_warn_after, price_pause_after FROM app_settings WHERE id = 1")).fetchone()
    return price_health.thresholds(row[0] if row else None, row[1] if row else None)


def _price_watchers(db, item_id: int) -> list:
    from sqlalchemy import text as _text

    return db.execute(_text("""
        SELECT u.id, u.email, u.username, u.full_name
        FROM item_watches iw
        JOIN users u ON u.id = iw.user_id
        WHERE iw.item_id = :item_id AND u.is_active = true AND u.email IS NOT NULL AND u.email != ''
    """), {"item_id": item_id}).fetchall()


def _price_admins(db) -> list:
    from sqlalchemy import text as _text

    return db.execute(_text("""
        SELECT id, email, username, full_name FROM users
        WHERE is_admin = :yes AND is_active = :yes AND email IS NOT NULL AND email != ''
    """), {"yes": True}).fetchall()


def _send_price_watch_emails(db, item, stage: str, reason: str, failures: int, pause_after: int) -> None:
    from app.services.email_digest import enqueue
    from app.core.email_templates import (
        price_watch_paused_admin_email,
        price_watch_paused_email,
        price_watch_warning_email,
    )

    label = price_health.reason_label(reason)
    detail = price_health.reason_help(reason)
    base_url = _frontend_url()
    watchers = _price_watchers(db, item.id)
    for watcher in watchers:
        name = watcher.full_name or watcher.username
        if stage == "warning":
            mail = price_watch_warning_email(name, item.title, label, detail, failures,
                                             max(pause_after - failures, 1), item.wishlist_id, item.id, base_url)
        else:
            mail = price_watch_paused_email(name, item.title, label, detail, failures,
                                            item.wishlist_id, item.id, base_url)
        enqueue(db, watcher.id, mail, audience='watcher', item_id=item.id, event_key=f'watch-{stage}-{reason}-{failures}')
    if stage == "paused" and watchers:
        for admin in _price_admins(db):
            mail = price_watch_paused_admin_email(admin.full_name or admin.username, item.title, label, detail,
                                                  failures, len(watchers), item.wishlist_id, item.id, base_url)
            enqueue(db, admin.id, mail, audience='admin', item_id=item.id, event_key=f'watch-{stage}-{reason}-{failures}')


def _record_price_failure(db, item_id: int, reason: str) -> None:
    from sqlalchemy import text as _text

    if not price_health.counts_against_item(reason):
        return
    try:
        now = datetime.utcnow()
        db.execute(_text(
            "UPDATE items SET price_fail_count = COALESCE(price_fail_count, 0) + 1, price_fail_reason = :reason,"
            " price_fail_since = COALESCE(price_fail_since, :now) WHERE id = :id"
        ), {"reason": reason, "now": now, "id": item_id})
        item = db.execute(_text(
            "SELECT id, title, wishlist_id, price_fail_count, price_warned_at, price_paused_at FROM items WHERE id = :id"
        ), {"id": item_id}).fetchone()
        if item is None or item.price_paused_at is not None:
            db.commit()
            return
        warn_after, pause_after = _price_watch_thresholds(db)
        failures = item.price_fail_count
        stage = None
        if failures >= pause_after:
            db.execute(_text(
                "UPDATE items SET price_paused_at = :now, price_warned_at = COALESCE(price_warned_at, :now) WHERE id = :id"
            ), {"now": now, "id": item_id})
            stage = "paused"
        elif failures >= warn_after and item.price_warned_at is None:
            db.execute(_text("UPDATE items SET price_warned_at = :now WHERE id = :id"), {"now": now, "id": item_id})
            stage = "warning"
        if stage:
            _send_price_watch_emails(db, item, stage, reason, failures, pause_after)
        db.commit()
    except Exception as exc:
        db.rollback()
        _log_error("price_watch", f"Could not record price failure ({type(exc).__name__})", item_id=item_id)


def _resume_phrase(seconds: float) -> str:
    minutes = max(int(seconds // 60), 1)
    if minutes < 90:
        return f"in about {minutes} minutes"
    return f"in about {round(minutes / 60)} hours"


def _send_fetch_tier_admin_email(template, *args):
    from app.services.email_digest import enqueue

    db = SessionLocal()
    try:
        base_url = _frontend_url()
        recipients = set()
        for admin in _price_admins(db):
            email = admin.email.strip()
            if not email or email.casefold() in recipients:
                continue
            recipients.add(email.casefold())
            mail = template(admin.full_name or admin.username, *args, base_url)
            enqueue(db, admin.id, mail, audience='admin', event_key=f'{template.__name__}:{args[0]}')
        db.commit()
    finally:
        db.close()


@app.task(name="tasks.notify_fetch_tier_unavailable")
def notify_fetch_tier_unavailable(tier: str, label: str, status: int):
    """Tell active admins that a paid fetch tier stopped accepting requests."""
    from app.core.email_templates import tier_unavailable_admin_email

    down = tier_health.unavailable_for(tier)
    resumes = _resume_phrase((down or {}).get("resume_at", time.time()) - time.time())
    _send_fetch_tier_admin_email(tier_unavailable_admin_email, label, tier_health.explain(status), resumes)


@app.task(name="tasks.notify_fetch_tier_recovered")
def notify_fetch_tier_recovered(label: str):
    """Tell active admins that the paid fetch tier has accepted a request again."""
    from app.core.email_templates import tier_recovered_admin_email

    _send_fetch_tier_admin_email(tier_recovered_admin_email, label)


@app.task(bind=True, max_retries=3, default_retry_delay=60,
          time_limit=350, soft_time_limit=320)
@_track_fetch("price_check")
def scrape_item_price(self, item_id: int, url: str, notify: bool = True):
    """Scrape price for a specific item using the full multi-tier pipeline.

    notify=False suppresses price-drop alerts — used for silent background checks
    on unwatched items so they still accumulate PriceHistory without emailing anyone.
    """
    from sqlalchemy import text as _text
    db = SessionLocal()
    method = None

    try:
        item_row = db.execute(
            _text("SELECT id, url, price, image_url, currency, title FROM items WHERE id = :id"),
            {"id": item_id},
        ).fetchone()
        if not item_row:
            return {"error": "Item not found"}

        # Use the same multi-tier pipeline as fetch_item_metadata, in polling mode (no webhook)
        result = _run_scraping_tiers(url, job_id=None, required=("price",))

        method = result.get("_method")
        if method in ("failed", None):
            err_detail = result.get("_error", result.get("_method", "unknown"))
            reason = price_health.classify_failure(result)
            if price_health.counts_against_item(reason):
                _log_error("price_watch", f"Price scrape failed ({err_detail}) for item {item_id}", url=url)
                db.execute(_text(
                    "UPDATE items SET last_price_check = :now, scraping_error = :err WHERE id = :id"
                ), {"now": datetime.utcnow(), "err": f"Could not retrieve price ({err_detail})", "id": item_id})
            else:
                db.execute(_text("UPDATE items SET scraping_error = :err WHERE id = :id"),
                           {"err": price_health.reason_label(reason), "id": item_id})
            db.commit()
            _record_price_failure(db, item_id, reason)
            log_fetch_failure(url, reason=reason, tried=result.get("_tried"),
                              detail=err_detail, **_fetch_context.get())
            log_fetch_attempt(url, method or "failed", success=False, **_fetch_context.get())
            return {"error": "Could not scrape price", "method": method}

        price = result.get("price")
        if price is not None:
            old_price = item_row.price
            # Opportunistically update image_url if we scraped one and item doesn't have one yet
            if result.get("image_url") and not item_row.image_url:
                db.execute(_text(
                    "UPDATE items SET price = :price, last_price_check = :now, image_url = :img,"
                    " scraping_error = NULL, price_fail_count = 0, price_fail_reason = NULL, price_fail_since = NULL,"
                    " price_warned_at = NULL, price_paused_at = NULL WHERE id = :id"
                ), {"price": price, "now": datetime.utcnow(), "img": result["image_url"], "id": item_id})
            else:
                db.execute(_text(
                    "UPDATE items SET price = :price, last_price_check = :now,"
                    " scraping_error = NULL, price_fail_count = 0, price_fail_reason = NULL, price_fail_since = NULL,"
                    " price_warned_at = NULL, price_paused_at = NULL WHERE id = :id"
                ), {"price": price, "now": datetime.utcnow(), "id": item_id})
            # Dedup: skip if an identical price was already recorded within the last hour
            # (protects against double-inserts on Celery retry)
            recent = db.execute(_text("""
                SELECT id FROM price_history
                WHERE item_id = :item_id AND price = :price
                AND recorded_at >= NOW() - INTERVAL '1 hour'
            """), {"item_id": item_id, "price": price}).fetchone()
            if not recent:
                db.execute(_text(
                    "INSERT INTO price_history (item_id, price) VALUES (:item_id, :price)"
                ), {"item_id": item_id, "price": price})
                db.commit()
                if notify and old_price and price < old_price:
                    send_price_alert.delay(item_id, old_price, price)
            else:
                db.commit()
            log_fetch_attempt(url, method, success=True, **_fetch_context.get())
            return {"success": True, "price": price, "old_price": old_price}
        else:
            reason = price_health.classify_failure(result)
            if price_health.counts_against_item(reason):
                _log_error("price_watch", f"No price found for item {item_id}", url=url)
                db.execute(_text(
                    "UPDATE items SET last_price_check = :now, scraping_error = :err WHERE id = :id"
                ), {"now": datetime.utcnow(), "err": "No price found on this page", "id": item_id})
            else:
                db.execute(_text("UPDATE items SET scraping_error = :err WHERE id = :id"),
                           {"err": price_health.reason_label(reason), "id": item_id})
            db.commit()
            _record_price_failure(db, item_id, reason)
            log_fetch_failure(url, reason=reason if reason == "checker_unavailable" else "no_price",
                              tried=result.get("_tried"),
                              detail="The page loaded but no price was found", **_fetch_context.get())
            log_fetch_attempt(url, method, success=False, reason=reason if reason == "checker_unavailable" else "no_price",
                              **_fetch_context.get())
            return {"error": "No price in scrape result"}

    except SoftTimeLimitExceeded:
        _log_error("price_watch", f"Task timed out (soft limit) for item {item_id}", url=url)
        db.rollback()
        _record_price_failure(db, item_id, price_health.classify_failure(timed_out=True))
        log_fetch_failure(url, reason="timeout", detail="Gave up waiting for the page", **_fetch_context.get())
        log_fetch_attempt(url, "soft_time_limit", **_fetch_context.get())
        return {"error": "soft_time_limit"}
    except Exception as exc:
        _log_error("price_watch", f"Exception scraping item {item_id}: {exc}", url=url)
        db.rollback()
        if self.request.retries >= self.max_retries:
            _record_price_failure(db, item_id, price_health.classify_failure(errored=True))
            log_fetch_failure(url, reason="service_error", detail=type(exc).__name__, **_fetch_context.get())
        log_fetch_attempt(url, method or "failed", success=False, reason="worker_error", **_fetch_context.get())
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
    finally:
        db.close()


def _clean_amazon_url(url: str) -> str:
    """Strip Amazon tracking/affiliate params, return canonical /dp/ASIN form."""
    try:
        from urllib.parse import urlparse, urlunparse, parse_qs, urlencode
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if "amazon." not in host:
            return url
        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", parsed.path)
        if m:
            asin = m.group(1)
            return urlunparse((parsed.scheme, parsed.netloc, f"/dp/{asin}", "", "", ""))
        keep = {"th"}
        params = {k: v for k, v in parse_qs(parsed.query, keep_blank_values=True).items() if k in keep}
        return urlunparse(parsed._replace(query=urlencode(params, doseq=True)))
    except Exception:
        return url


# Country code → ISO 4217 currency mapping (used for URL path and HTML lang detection)
_LOCALE_CURRENCY_MAP: dict[str, str] = {
    "NZ": "NZD", "AU": "AUD", "GB": "GBP", "UK": "GBP",
    "US": "USD", "CA": "CAD", "IE": "EUR",
    "DE": "EUR", "FR": "EUR", "IT": "EUR", "ES": "EUR",
    "NL": "EUR", "BE": "EUR", "AT": "EUR", "PT": "EUR",
    "FI": "EUR", "GR": "EUR", "LU": "EUR", "SK": "EUR",
    "SI": "EUR", "CY": "EUR", "MT": "EUR", "EE": "EUR",
    "LV": "EUR", "LT": "EUR",
    "JP": "JPY", "SG": "SGD", "IN": "INR", "ZA": "ZAR",
    "CH": "CHF", "SE": "SEK", "NO": "NOK", "DK": "DKK",
    "BR": "BRL", "AE": "AED", "MX": "MXN", "HK": "HKD",
    "KR": "KRW", "CN": "CNY", "TW": "TWD", "TH": "THB",
    "MY": "MYR", "PH": "PHP", "SA": "SAR", "QA": "QAR",
    "KW": "KWD", "EG": "EGP", "NG": "NGN",
}

# Known ISO 4217 currency codes (to validate extracted 3-letter codes)
_KNOWN_CURRENCIES: set[str] = {
    "NZD", "AUD", "USD", "GBP", "EUR", "CAD", "HKD", "SGD",
    "JPY", "CHF", "SEK", "NOK", "DKK", "INR", "BRL", "MXN",
    "ZAR", "AED", "KRW", "CNY", "TWD", "THB", "MYR", "PHP",
    "SAR", "QAR", "KWD", "EGP", "NGN", "TRY", "UAH", "IDR",
    "VND", "PKR", "BDT", "CZK", "PLN", "HUF", "RON", "BGN",
    "HRK", "RUB", "ILS", "CLP", "COP", "PEN", "ARS",
}


def _detect_currency_from_text(text: str) -> str | None:
    """Extract ISO 4217 code from a price display string (e.g. 'NZ$299', '£29.99', 'EUR 15').
    Returns None for ambiguous bare $ — caller should resolve via URL/lang context."""
    if not text:
        return None
    text = text.strip()
    # Explicit ISO codes: 3 uppercase letters not surrounded by other letters
    # Matches "NZD 299", "NZD299", "299 GBP", "GBP399.00", "EUR15"
    iso_m = re.search(r'(?<![A-Z])([A-Z]{3})(?![A-Z])', text)
    if iso_m and iso_m.group(1) in _KNOWN_CURRENCIES:
        return iso_m.group(1)
    # Prefixed dollar variants: NZ$, AU$/A$, US$, CA$/C$, HK$, SG$, R$ (BRL)
    prefix_map = [
        (r'^NZ\$', "NZD"), (r'^AU?\$', "AUD"), (r'^US\$', "USD"),
        (r'^CA?\$', "CAD"), (r'^HK\$', "HKD"), (r'^SG\$', "SGD"),
        (r'^R\$', "BRL"),
    ]
    for pattern, code in prefix_map:
        if re.match(pattern, text, re.IGNORECASE):
            return code
    # Unambiguous single-char symbols
    symbol_map = [
        ("£", "GBP"), ("€", "EUR"), ("¥", "JPY"),
        ("₹", "INR"), ("₩", "KRW"), ("₺", "TRY"),
        ("฿", "THB"), ("₴", "UAH"),
    ]
    for sym, code in symbol_map:
        if sym in text:
            return code
    # Bare $ is ambiguous — return None, let context resolve it
    return None


def _infer_currency_from_context(url: str, soup=None) -> str | None:
    """Infer ISO 4217 currency via URL path locale → HTML lang attr → TLD (priority order)."""
    # 1. URL path locale: /en-NZ/, /en_AU/, /nz/, etc.
    try:
        path = urllib.parse.urlparse(url).path
        # Match locale patterns: /en-NZ/, /fr-CA/, /nz/, /au/ as path segment
        m = re.search(r"(?:^|/)(?:[a-z]{2}[-_])?([a-z]{2})(?:/|$)", path, re.IGNORECASE)
        if m:
            country = m.group(1).upper()
            if country in _LOCALE_CURRENCY_MAP:
                return _LOCALE_CURRENCY_MAP[country]
    except Exception:
        pass

    # 2. HTML lang attribute: <html lang="en-NZ">, <html lang="de">
    if soup is not None:
        try:
            html_tag = soup.find("html")
            lang = (html_tag.get("lang") or "").strip() if html_tag else ""
            if lang:
                parts = re.split(r"[-_]", lang)
                if len(parts) >= 2:
                    country = parts[1].upper()
                    if country in _LOCALE_CURRENCY_MAP:
                        return _LOCALE_CURRENCY_MAP[country]
                lang_only = {
                    "de": "EUR", "fr": "EUR", "it": "EUR", "es": "EUR",
                    "nl": "EUR", "pt": "EUR", "fi": "EUR", "el": "EUR",
                    "ja": "JPY", "ko": "KRW", "zh": "CNY",
                }
                if parts[0].lower() in lang_only:
                    return lang_only[parts[0].lower()]
        except Exception:
            pass

    # 3. TLD fallback
    tld_map = [
        (".co.nz", "NZD"), (".nz", "NZD"),
        (".com.au", "AUD"), (".net.au", "AUD"), (".org.au", "AUD"), (".au", "AUD"),
        (".co.uk", "GBP"), (".org.uk", "GBP"), (".uk", "GBP"),
        (".ca", "CAD"),
        (".de", "EUR"), (".fr", "EUR"), (".it", "EUR"), (".es", "EUR"),
        (".nl", "EUR"), (".be", "EUR"), (".at", "EUR"), (".pt", "EUR"),
        (".jp", "JPY"), (".sg", "SGD"), (".in", "INR"), (".za", "ZAR"),
        (".ch", "CHF"), (".se", "SEK"), (".no", "NOK"), (".dk", "DKK"),
        (".br", "BRL"), (".ae", "AED"), (".mx", "MXN"), (".hk", "HKD"),
        (".kr", "KRW"), (".cn", "CNY"), (".tw", "TWD"), (".th", "THB"),
    ]
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        for suffix, currency in tld_map:
            if host.endswith(suffix):
                return currency
    except Exception:
        pass
    return None


_CSS_LEAK_RE = re.compile(r"\{[^{}]{0,300}?:[^{}]{0,300}?;[^{}]{0,300}?\}")


def _clean_description(text) -> str | None:
    """Reject description text that looks like leaked CSS.

    Some sites' SEO meta tags or JSON-LD occasionally get seeded with stray stylesheet
    content instead of real copy (e.g. mightyape.co.nz's og:description literally contains
    `.radioHideLabel { cursor: pointer; } ...`) — surfacing that as a product description is
    worse than having none.
    """
    if not text or not isinstance(text, str):
        return None
    if _CSS_LEAK_RE.search(text):
        return None
    return text


def _extract_metadata_from_html(html: str, url: str) -> dict:
    """Parse rendered HTML and extract product metadata via JSON-LD, OG tags, and CSS selectors."""
    result: dict = {
        "title": None, "description": None, "image_url": None,
        "price": None, "price_min": None, "price_max": None, "currency": None,
    }
    soup = BeautifulSoup(html, "lxml")
    # Track raw price text so we can attempt currency extraction from it later
    _price_raw_text: str = ""

    # 1. JSON-LD structured data (most reliable for product pages)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            items_ld = data if isinstance(data, list) else [data]
            for item in items_ld:
                if item.get("@type") in ("Product", "product"):
                    result["title"] = result["title"] or item.get("name")
                    result["description"] = result["description"] or _clean_description(item.get("description"))
                    img = item.get("image")
                    if img and not result["image_url"]:
                        result["image_url"] = img[0] if isinstance(img, list) else img
                    offers = item.get("offers", {})
                    # AggregateOffer: has lowPrice/highPrice
                    if isinstance(offers, dict) and offers.get("@type") == "AggregateOffer":
                        try:
                            lo = float(offers.get("lowPrice", 0)) or None
                            hi = float(offers.get("highPrice", 0)) or None
                            if lo:
                                result["price"] = result["price"] or lo
                                if hi and hi != lo:
                                    result["price_min"] = lo
                                    result["price_max"] = hi
                        except (ValueError, TypeError):
                            pass
                        result["currency"] = result["currency"] or offers.get("priceCurrency")
                    elif isinstance(offers, list) and offers:
                        # Multiple Offer objects — collect all prices
                        prices = []
                        for offer in offers:
                            try:
                                p = float(offer.get("price", 0))
                                if p > 0:
                                    prices.append(p)
                            except (ValueError, TypeError):
                                pass
                            result["currency"] = result["currency"] or offer.get("priceCurrency")
                        if prices:
                            lo, hi = min(prices), max(prices)
                            result["price"] = result["price"] or lo
                            if hi != lo:
                                result["price_min"] = lo
                                result["price_max"] = hi
                    elif isinstance(offers, dict) and offers:
                        if not result["price"]:
                            try:
                                result["price"] = float(offers.get("price", 0)) or None
                            except (ValueError, TypeError):
                                pass
                        result["currency"] = result["currency"] or offers.get("priceCurrency")
                    break
        except Exception:
            continue

    # 2. Open Graph + product meta tags
    def meta_content(*args: tuple) -> str | None:
        """Return content from first matching meta tag (by property or name)."""
        for attr, val in args:
            tag = soup.find("meta", {attr: val})
            if tag and tag.get("content"):
                return tag["content"]
        return None

    result["title"] = result["title"] or meta_content(("property", "og:title"), ("name", "og:title"))
    result["image_url"] = result["image_url"] or meta_content(("property", "og:image"))
    result["description"] = result["description"] or _clean_description(meta_content(
        ("property", "og:description"), ("name", "description")
    ))
    if not result["price"]:
        raw_price = meta_content(
            ("property", "og:price:amount"), ("property", "product:price:amount")
        )
        if raw_price:
            try:
                result["price"] = float(re.sub(r"[^\d.]", "", raw_price)) or None
                _price_raw_text = raw_price
            except ValueError:
                pass
    if not result["currency"]:
        result["currency"] = meta_content(
            ("property", "og:price:currency"),
            ("property", "product:price:currency"),
            ("name", "currency"),
        )

    # 2a. itemprop="priceCurrency" element
    if not result["currency"]:
        pc_el = soup.find(attrs={"itemprop": "priceCurrency"})
        if pc_el:
            result["currency"] = pc_el.get("content") or pc_el.get_text(strip=True) or None

    # 3. CSS selector price fallback
    if not result["price"]:
        _from_host = url.lower()
        price_selectors = [
            "[itemprop='price']", "[itemprop='offerPrice']",
            ".price__current", ".product-price__amount", ".product__price",
            ".price-current", ".current-price", ".sale-price", ".offer-price",
            ".product-price", ".pdp-price", ".price--sale", ".price--regular",
            "#product-price", "#productPrice", ".price-characteristic",
            ".price__sale", ".price__regular",
            "#priceblock_ourprice", "#priceblock_dealprice",
            "span[data-a-color='price'] span.a-offscreen",
        ]
        if "amazon." in _from_host:
            for sp in soup.select("span.a-offscreen"):
                txt = sp.get_text(strip=True).replace("\xa0", " ")
                if txt:
                    if not result["currency"]:
                        result["currency"] = _detect_currency_from_text(txt)
                    cleaned = re.sub(r"[^\d.]", "", txt)
                    try:
                        val = float(cleaned)
                        if val > 0:
                            result["price"] = val
                            _price_raw_text = txt
                            break
                    except ValueError:
                        pass
        else:
            for sel in price_selectors:
                el = soup.select_one(sel)
                if el:
                    raw = el.get("content") or el.get_text(strip=True).replace("\xa0", " ")
                    if raw:
                        if not result["currency"]:
                            result["currency"] = _detect_currency_from_text(raw)
                        cleaned = re.sub(r"[^\d.]", "", raw)
                        try:
                            val = float(cleaned)
                            if val > 0:
                                result["price"] = val
                                _price_raw_text = raw
                                break
                        except ValueError:
                            pass

    # 4. Title fallback
    if not result["title"]:
        h1 = soup.find("h1")
        if h1:
            h1_text = h1.get_text(separator=" ", strip=True)
            if len(h1_text) > 3:
                result["title"] = re.sub(r"\s{2,}", " ", h1_text)[:200]
    if not result["title"] and soup.title:
        page_title = soup.title.string.strip() if soup.title.string else None
        if page_title:
            page_title = re.split(r"\s*[\|–—-]\s*[A-Z]", page_title)[0].strip()
            result["title"] = page_title or None

    # 5. Image fallback
    if not result["image_url"]:
        for img_sel in ["[itemprop='image']", ".product-image img", ".product__image img",
                        ".pdp-image img", "#product-image img"]:
            img_el = soup.select_one(img_sel)
            if img_el:
                src = img_el.get("src") or img_el.get("data-src") or img_el.get("data-lazy-src")
                if src and src.startswith("http"):
                    result["image_url"] = src
                    break

    # Trim description
    if result["description"] and len(result["description"]) > 500:
        result["description"] = result["description"][:500].rsplit(" ", 1)[0] + "…"

    # 6. Currency fallback: URL path locale → HTML lang attr → TLD
    if not result["currency"]:
        result["currency"] = _infer_currency_from_context(url, soup)

    # 7. If currency is still missing but we saw a bare '$' in price text, resolve via context
    if not result["currency"] and _price_raw_text and "$" in _price_raw_text:
        ctx = _infer_currency_from_context(url, soup)
        if ctx in {"NZD", "AUD", "CAD", "HKD", "SGD"}:
            result["currency"] = ctx  # dollar-region from URL/lang
        elif ctx is None:
            result["currency"] = "USD"  # bare $ with no regional context → USD

    # Drop None values; also drop price_min/price_max if they're identical (no real range)
    out = {k: v for k, v in result.items() if v is not None}
    if out.get("price_min") is not None and out.get("price_min") == out.get("price_max"):
        out.pop("price_min", None)
        out.pop("price_max", None)
    return out


# One fetch must finish inside the UI's 300 s polling window and the task's 320 s soft limit,
# so every tier draws its timeout from a shared per-fetch budget.
_PIPELINE_BUDGET_SECONDS = 270
_MIN_TIER_SECONDS = 10
_pipeline_deadline: contextvars.ContextVar = contextvars.ContextVar("pipeline_deadline", default=None)
_tier_outages: contextvars.ContextVar = contextvars.ContextVar("tier_outages", default=None)


def _note_outage(tier_key: str) -> None:
    outages = _tier_outages.get()
    if outages is not None and tier_key not in outages:
        outages.append(tier_key)


def _tier_timeout(default: float) -> float:
    """Return default, capped to the time left in this fetch's budget (0 when exhausted)."""
    deadline = _pipeline_deadline.get()
    if deadline is None:
        return default
    remaining = deadline - time.monotonic()
    if remaining < _MIN_TIER_SECONDS:
        return 0
    return min(default, remaining)


def scrape_metadata_with_byparr(url: str, byparr_url: str, timeout: float = 70) -> dict:
    """Send URL through Byparr (FlareSolverr-compatible API) to bypass Cloudflare/bot protection.

    Byparr spins up a real Camoufox (hardened Firefox) browser session, solves any
    Cloudflare challenge, and returns the fully-rendered page HTML + cookies.
    """
    import urllib.error as _urlerr
    import urllib.request as _req
    payload = json.dumps({
        "cmd": "request.get",
        "url": url,
        "maxTimeout": int(max(timeout - 10, 5) * 1000),
    }).encode()
    request = _req.Request(
        f"{byparr_url}/v1",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _req.urlopen(request, timeout=timeout) as resp:
            data = json.loads(resp.read())
    except _urlerr.HTTPError as e:
        # e's str() is just the status line (e.g. "HTTP Error 500: Internal Server Error") —
        # the response body usually has the actual reason, so surface it instead of losing it.
        try:
            body = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            body = ""
        detail = f": {body}" if body.strip() else ""
        raise RuntimeError(f"Byparr request failed: HTTP {e.code} {e.reason}{detail}")
    except Exception as e:
        raise RuntimeError(f"Byparr request failed: {e}")

    if data.get("status") != "ok":
        raise RuntimeError(f"Byparr returned non-ok status: {data.get('status')} — {data.get('message', '')}")

    solution = data.get("solution", {})
    html = solution.get("response", "")
    http_status = solution.get("status", 200)

    if not html:
        raise RuntimeError("Byparr returned empty response body")
    if _is_bot_protected(html, http_status):
        raise RuntimeError("Byparr response still bot-protected")

    result = _extract_metadata_from_html(html, url)
    return result


_BROWSERQL_PLAIN = (
    "mutation Fetch($u: String!) {"
    " goto(url: $u, waitUntil: load) { status }"
    " html { html } }"
)
_BROWSERQL_SOLVE = (
    "mutation Fetch($u: String!) {"
    " goto(url: $u, waitUntil: load) { status }"
    " solve(type: datadome) { found solved }"
    " html { html } }"
)
_BROWSERQL_FIRST_ATTEMPT_MAX_SECONDS = 70
_BROWSERQL_SOLVE_MIN_SECONDS = 40


def _browserql_html(
    url: str,
    browserless_url: str,
    token: str | None,
    proxy: str,
    proxy_country: str,
    solve: bool,
    timeout: float,
    label: str,
) -> str:
    """One BrowserQL run: open the page in a real browser and return its HTML.

    A navigation timeout is not fatal on its own. Heavy storefronts often hit the 30 second
    load wait but still hand back a fully rendered page, so HTML in the response wins over
    an error in the same response.
    """
    import urllib.error as _urlerr
    import urllib.parse as _urlparse
    import urllib.request as _req

    params = {"timeout": str(int(timeout * 1000))}
    if token:
        params["token"] = token
    if proxy:
        params["proxy"] = proxy
        params["proxySticky"] = "true"
        if proxy_country:
            params["proxyCountry"] = proxy_country

    body = {"query": _BROWSERQL_SOLVE if solve else _BROWSERQL_PLAIN, "variables": {"u": url}}
    request = _req.Request(
        f"{browserless_url}/chromium/bql?{_urlparse.urlencode(params)}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _req.urlopen(request, timeout=timeout + 10) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except _urlerr.HTTPError as e:
        try:
            detail_body = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            detail_body = ""
        detail = f": {detail_body}" if detail_body.strip() else ""
        if tier_health.is_unavailable_status(e.code):
            raise tier_health.TierUnavailable(label, e.code, detail_body.strip()[:200])
        raise RuntimeError(f"{label} request failed: HTTP {e.code} {e.reason}{detail}")
    except Exception as e:
        raise RuntimeError(f"{label} request failed: {e}")

    html = (((payload.get("data") or {}).get("html")) or {}).get("html") or ""
    if not html:
        errors = payload.get("errors") or []
        message = errors[0].get("message", "") if errors else ""
        raise RuntimeError(f"{label} returned no page: {message or 'empty response'}")
    return html


def _scrape_with_browserql(
    url: str,
    browserless_url: str,
    token: str | None,
    proxy: str,
    proxy_country: str,
    label: str,
    timeout: float,
) -> str:
    """Load the page through BrowserQL, adding the DataDome solver only if the first page is blocked.

    The solver waits up to 30 seconds for a challenge to appear, so it is not worth paying for
    on every fetch. It also needs real time left, so it is skipped when the budget is nearly spent.
    """
    started = time.time()
    html = _browserql_html(
        url, browserless_url, token, proxy, proxy_country, False,
        min(timeout, _BROWSERQL_FIRST_ATTEMPT_MAX_SECONDS), label,
    )
    if not _is_bot_protected(html, 200):
        return html

    remaining = timeout - (time.time() - started)
    if remaining < _BROWSERQL_SOLVE_MIN_SECONDS:
        return html
    return _browserql_html(url, browserless_url, token, proxy, proxy_country, True, remaining, label)


def scrape_metadata_with_browserless(
    url: str,
    browserless_url: str,
    token: str | None,
    *,
    proxy: str = "",
    proxy_country: str = "",
    mode: str = "content",
    label: str = "Browserless",
    timeout: int = 70,
) -> dict:
    """Render the page with Browserless (headless Chrome) and extract metadata from the HTML.

    /content executes JS and returns the fully-rendered DOM — useful for JS-rendered
    storefronts, but it doesn't solve bot-protection challenges the way Byparr does.
    mode="unblock" uses /chromium/unblock instead, Browserless's bot-detection bypass.
    mode="browserql" drives a real browser through BrowserQL and, if the first page is a
    DataDome block, retries once with the DataDome solver. Mighty Ape needs this mode.

    Browserless's REST API only accepts the token as a `?token=` query parameter, not an
    Authorization header — see https://docs.browserless.io/rest-apis/content. The hosted
    service also takes `proxy` (residential or datacenter) and `proxyCountry` there; they
    are billed per MB, so they are only sent when configured.
    """
    if mode == "browserql":
        html = _scrape_with_browserql(url, browserless_url, token, proxy, proxy_country, label, timeout)
        if _is_bot_protected(html, 200):
            raise RuntimeError(f"{label} response still bot-protected")
        return _extract_metadata_from_html(html, url)

    import urllib.error as _urlerr
    import urllib.parse as _urlparse
    import urllib.request as _req

    params = {}
    if token:
        params["token"] = token
    if proxy:
        params["proxy"] = proxy
        if proxy_country:
            params["proxyCountry"] = proxy_country
    query = f"?{_urlparse.urlencode(params)}" if params else ""

    if mode == "unblock":
        endpoint = "/chromium/unblock"
        body = {"url": url, "content": True, "cookies": False, "browserWSEndpoint": False, "screenshot": False}
    else:
        endpoint = "/content"
        body = {"url": url}

    request = _req.Request(
        f"{browserless_url}{endpoint}{query}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _req.urlopen(request, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except _urlerr.HTTPError as e:
        try:
            detail_body = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            detail_body = ""
        detail = f": {detail_body}" if detail_body.strip() else ""
        if tier_health.is_unavailable_status(e.code):
            raise tier_health.TierUnavailable(label, e.code, detail_body.strip()[:200])
        raise RuntimeError(f"{label} request failed: HTTP {e.code} {e.reason}{detail}")
    except Exception as e:
        raise RuntimeError(f"{label} request failed: {e}")

    if mode == "unblock" and html.lstrip().startswith("{"):
        try:
            html = json.loads(html).get("content") or ""
        except ValueError:
            raise RuntimeError(f"{label} returned an unreadable unblock response")

    if not html:
        raise RuntimeError(f"{label} returned empty response body")
    if _is_bot_protected(html, 200):
        raise RuntimeError(f"{label} response still bot-protected")

    return _extract_metadata_from_html(html, url)


class FirecrawlRefused(RuntimeError):
    """An access refusal or verification challenge must end this fetch pipeline."""


def _firecrawl_v2_route_missing(response) -> bool:
    """Only retry a definitively missing API route, never a target-page 404."""
    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if response.status_code != 404 or content_type != "text/html":
        return False
    # Express's default missing-route response names the actual HTTP method
    # and path. An ambiguous JSON error or generic 404 is not sufficient.
    body = response.content[:1024].decode("utf-8", errors="replace")
    return bool(re.fullmatch(
        r"\s*(?:<!DOCTYPE html>\s*<html>\s*<head>.*?</head>\s*<body>\s*)?"
        r"(?:<pre>)?Cannot POST /v2/scrape(?:</pre>)?"
        r"(?:\s*</body>\s*</html>)?\s*",
        body, flags=re.DOTALL | re.IGNORECASE,
    ))


def scrape_metadata_with_firecrawl(url: str, firecrawl_url: str, api_key: str | None, timeout: float = 70) -> dict:
    """Use the current Firecrawl v2 API and extract metadata from ordinary raw HTML."""
    import requests

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    base = firecrawl_url.rstrip("/")
    deadline = time.monotonic() + timeout
    for version, payload_format in ((2, "rawHtml"), (1, "html")):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("Firecrawl request timed out")
        try:
            response = requests.post(
                f"{base}/v{version}/scrape",
                json={"url": url, "formats": [payload_format]},
                headers=headers, timeout=remaining, allow_redirects=False,
            )
        except requests.RequestException as exc:
            # Do not log provider bodies, URLs or credentials from exceptions.
            raise RuntimeError(f"Firecrawl request failed ({type(exc).__name__})") from None
        if version == 2 and _firecrawl_v2_route_missing(response):
            continue
        break

    if response.status_code in (401, 403, 404, 429, 451, 503):
        raise FirecrawlRefused(f"Firecrawl request refused or unavailable: HTTP {response.status_code}")
    if response.status_code != 200:
        raise RuntimeError(f"Firecrawl request failed: HTTP {response.status_code}")

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError("Firecrawl returned invalid JSON") from None
    result = data.get("data") if isinstance(data, dict) else None
    metadata = result.get("metadata") if isinstance(result, dict) else None
    page_status = metadata.get("statusCode") if isinstance(metadata, dict) else None
    if type(page_status) is int and not (200 <= page_status < 300 or page_status == 304):
        raise FirecrawlRefused(f"Retailer request did not succeed: HTTP {page_status}")
    if not isinstance(data, dict) or data.get("success") is not True or not isinstance(result, dict):
        raise RuntimeError("Firecrawl returned failure")
    # A successful API request does not guarantee a successful target fetch.
    if type(page_status) is not int:
        raise RuntimeError("Firecrawl did not report a successful target-page status")
    html = result.get(payload_format)
    if not isinstance(html, str) or not html:
        raise RuntimeError("Firecrawl returned empty HTML")
    if _is_bot_protected(html, page_status):
        raise FirecrawlRefused("Firecrawl response still bot-protected")

    return _extract_metadata_from_html(html, url)


def _is_shopify_store(html: str) -> bool:
    """Detect a Shopify store from page HTML."""
    return "Shopify.shop" in html or "cdn.shopify.com" in html


def _fetch_shopify_json(url: str) -> dict:
    """Fetch structured product data from Shopify's /products/{handle}.json endpoint.
    Returns full metadata dict (with price_min/price_max) or {} on failure."""
    try:
        from curl_cffi import requests as _cffi
        parsed = urllib.parse.urlparse(url)
        m = re.search(r"/products/([^/?#]+)", parsed.path)
        if not m:
            return {}
        handle = m.group(1)
        # Extract specific variant ID if present
        qs = urllib.parse.parse_qs(parsed.query)
        variant_id = qs.get("variant", [None])[0]

        json_url = f"{parsed.scheme}://{parsed.netloc}/products/{handle}.json"
        resp = _cffi.get(json_url, impersonate="chrome131", allow_redirects=True, timeout=10.0)
        if resp.status_code != 200:
            return {}
        data = resp.json().get("product", {})
        if not data:
            return {}

        title = data.get("title")
        # Strip HTML tags from body_html for description
        body_html = data.get("body_html") or ""
        description = _clean_description(BeautifulSoup(body_html, "lxml").get_text(" ", strip=True)[:500] or None)

        images = data.get("images", [])
        image_url = images[0]["src"] if images else None

        variants = data.get("variants", [])
        prices = []
        specific_price = None
        for v in variants:
            try:
                p = float(v.get("price", 0))
                if p > 0:
                    prices.append(p)
                    if variant_id and str(v.get("id")) == str(variant_id):
                        specific_price = p
            except (ValueError, TypeError):
                pass

        if not prices:
            return {}

        price_min = min(prices)
        price_max = max(prices)
        price = specific_price if specific_price is not None else price_min

        currency = _infer_currency_from_context(url)
        result: dict = {"title": title, "price": price, "currency": currency,
                        "image_url": image_url, "_method": "shopify_json"}
        if description:
            result["description"] = description
        if price_min != price_max:
            result["price_min"] = price_min
            result["price_max"] = price_max
        return {k: v for k, v in result.items() if v is not None}
    except Exception as e:
        print(f"Shopify JSON fetch failed for {url}: {e}")
        return {}


def _try_shopify_shortcut(url: str, html: str | None = None) -> dict:
    """Return Shopify JSON result if this looks like a Shopify product URL, else {}."""
    parsed = urllib.parse.urlparse(url)
    if not re.search(r"/products/[^/?#]+", parsed.path):
        return {}
    if html is not None and not _is_shopify_store(html):
        return {}
    return _fetch_shopify_json(url)


_FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-NZ,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    # Client Hints and Fetch Metadata — sent by real Chrome; absence is a bot signal
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}


def _run_tier_curl_cffi(url: str) -> dict | None:
    """curl_cffi — TLS/JA3 fingerprint impersonation (bypasses Cloudflare, Akamai).

    A 404/410 response means the page genuinely doesn't exist, so it's returned with
    `_method: "failed"` as a terminal result rather than None — no other tier will find a
    page that isn't there, so there's no point letting the pipeline keep escalating.
    """
    from curl_cffi import requests as _cffi

    try:
        budget = _tier_timeout(15.0)
        if not budget:
            return None
        response = _cffi.get(url, impersonate="chrome131", headers=_FETCH_HEADERS,
                             allow_redirects=True, timeout=budget)
        if response.status_code in (404, 410):
            return {"_method": "failed", "_error": f"HTTP {response.status_code}"}
        html = response.text
        if _is_bot_protected(html, response.status_code):
            print(f"Bot protection detected via curl_cffi for {url} (HTTP {response.status_code})")
            return None
        if _is_shopify_store(html):
            shopify_result = _try_shopify_shortcut(url, html=html)
            if shopify_result.get("title") or shopify_result.get("price"):
                return shopify_result
        result = _extract_metadata_from_html(html, url)
        if result.get("price") or result.get("description") or result.get("title"):
            result["_method"] = "curl_cffi"
            return result
        return None
    except Exception as e:
        print(f"curl_cffi tier failed for {url}: {e}")
        _log_error("fetch", f"curl_cffi error: {e}", url=url, stage="fetcher", method="curl_cffi")
        return None


def _byparr_limit() -> int:
    try:
        return max(1, int(os.environ.get("BYPARR_MAX_CONCURRENCY", "2")))
    except ValueError:
        return 2


def _byparr_client():
    return _redis_lib.Redis.from_url(_REDIS_URL, socket_connect_timeout=2, socket_timeout=5)


def _run_tier_byparr(url: str) -> dict | None:
    """Byparr — hardened Firefox (Camoufox) that solves Cloudflare challenges including Turnstile."""
    byparr_url = _resolve_byparr_url()
    if not byparr_url:
        return None
    if not _tier_timeout(70):
        return None
    try:
        with byparr_slots.slot(_byparr_client(), _byparr_limit(), wait=30, lease=100) as acquired:
            if not acquired:
                print(f"Byparr tier skipped for {url}: all slots busy")
                return None
            budget = _tier_timeout(70)
            if not budget:
                return None
            result = scrape_metadata_with_byparr(url, byparr_url, timeout=budget)
        if result.get("price") or result.get("description") or result.get("title"):
            result["_method"] = "byparr"
            return result
        return None
    except Exception as e:
        print(f"Byparr tier failed for {url}: {e}")
        _log_error("fetch", f"byparr error: {e}", url=url, stage="fetcher", method="byparr")
        return None


def _run_tier_browserless(url: str) -> dict | None:
    """Browserless — plain headless Chrome rendering (no bot-challenge solving)."""
    browserless_url, browserless_token = _resolve_browserless_config()
    if not browserless_url:
        return None
    budget = _tier_timeout(70)
    if not budget:
        return None
    try:
        result = scrape_metadata_with_browserless(url, browserless_url, browserless_token, timeout=budget)
        if result.get("price") or result.get("description") or result.get("title"):
            result["_method"] = "browserless"
            return result
        return None
    except Exception as e:
        print(f"Browserless tier failed for {url}: {e}")
        _log_error("fetch", f"browserless error: {e}", url=url, stage="fetcher", method="browserless")
        return None


def _run_tier_browserless_cloud(url: str) -> dict | None:
    """Browserless Cloud — hosted browserless.io, optionally through its residential proxy
    and its /unblock bot-detection bypass. Metered, so it is last in the default order.

    When the account refuses requests (plan used up, bad token, too many browsers) the tier
    pauses itself and the failure is flagged as ours, so no item's price watch pays for it."""
    config = _resolve_browserless_cloud_config()
    if not config["token"]:
        return None
    if tier_health.unavailable_for(_CLOUD_TIER):
        _note_outage(_CLOUD_TIER)
        return None
    if tier_health.limit_reached(_CLOUD_TIER, config["limit"]):
        _note_outage(_CLOUD_TIER)
        if tier_health.claim_notice(_CLOUD_TIER, "limit_noted"):
            _log_error("fetch", "browserless_cloud monthly fetch limit reached; tier skipped until next month",
                       stage="fetcher", method=_CLOUD_TIER)
        return None
    budget = _tier_timeout(150 if config["mode"] == "browserql" else 90)
    if not budget:
        return None
    tier_health.record_call(_CLOUD_TIER)
    started_at = time.time()
    try:
        result = scrape_metadata_with_browserless(
            url,
            config["url"],
            config["token"],
            proxy=config["proxy"],
            proxy_country=config["proxy_country"],
            mode=config["mode"],
            label="Browserless Cloud",
            timeout=budget,
        )
        if tier_health.recover(_CLOUD_TIER, started_at):
            notify_fetch_tier_recovered.delay("Browserless Cloud")
        if result.get("price") or result.get("description") or result.get("title"):
            result["_method"] = "browserless_cloud"
            return result
        return None
    except tier_health.TierUnavailable as e:
        _note_outage(_CLOUD_TIER)
        if tier_health.trip(_CLOUD_TIER, "Browserless Cloud", e.status):
            _log_error("fetch", f"browserless_cloud paused after HTTP {e.status}", url=url, stage="fetcher",
                       method=_CLOUD_TIER)
            notify_fetch_tier_unavailable.delay(_CLOUD_TIER, "Browserless Cloud", e.status)
        return None
    except Exception as e:
        print(f"Browserless Cloud tier failed for {url}: {e}")
        _log_error("fetch", f"browserless_cloud error: {e}", url=url, stage="fetcher", method="browserless_cloud")
        return None


def _run_tier_firecrawl(url: str) -> dict | None:
    """Firecrawl — self-hosted scraper with its own JS rendering."""
    firecrawl_url, firecrawl_api_key = _resolve_firecrawl_config()
    if not firecrawl_url:
        return None
    budget = _tier_timeout(70)
    if not budget:
        return None
    try:
        result = scrape_metadata_with_firecrawl(url, firecrawl_url, firecrawl_api_key, timeout=budget)
        if result.get("price") or result.get("description") or result.get("title"):
            result["_method"] = "firecrawl"
            return result
        return None
    except FirecrawlRefused as e:
        _log_error("fetch", str(e), url=url, stage="fetcher", method="firecrawl")
        return {"_method": "failed", "_error": "firecrawl_refused"}
    except Exception as e:
        print(f"Firecrawl tier failed for {url}: {e}")
        _log_error("fetch", f"firecrawl error: {e}", url=url, stage="fetcher", method="firecrawl")
        return None


_TIER_RUNNERS = {
    "curl_cffi": _run_tier_curl_cffi,
    "byparr": _run_tier_byparr,
    "browserless": _run_tier_browserless,
    "firecrawl": _run_tier_firecrawl,
    "browserless_cloud": _run_tier_browserless_cloud,
}


_METADATA_FIELDS = ("title", "price", "image_url")
_PRICE_FIELDS = ("price", "price_min", "price_max", "currency")


def _missing_fields(result: dict, required) -> list:
    return [field for field in required if result.get(field) in (None, "")]


def _merge_tier_results(base: dict | None, new: dict) -> dict:
    """Fill what an earlier tier missed from a later one without overwriting anything found.

    A price, its range and its currency always come from the same tier."""
    if base is None:
        return dict(new)
    merged = dict(base)
    if merged.get("price") is None and new.get("price") is not None:
        for key in _PRICE_FIELDS:
            merged.pop(key, None)
            if new.get(key) is not None:
                merged[key] = new[key]
        merged["_method"] = new.get("_method", merged.get("_method"))
    for key in ("title", "description", "image_url"):
        if merged.get(key) in (None, "") and new.get(key) not in (None, ""):
            merged[key] = new[key]
    return merged


def _run_scraping_tiers(url: str, job_id: str | None = None, required: tuple = _METADATA_FIELDS) -> dict:
    """Shared multi-tier scraping: an unconditional Shopify JSON shortcut, then the
    admin-configured tier order (default: curl_cffi → Byparr → Browserless → Firecrawl → Browserless Cloud)."""
    url = _clean_amazon_url(url)
    _pipeline_deadline.set(time.monotonic() + _PIPELINE_BUDGET_SECONDS)
    _tier_outages.set([])

    # Shopify shortcut: /products/{handle} URLs get structured JSON directly — fast & bot-free.
    # Always tried first regardless of the configured order; it's free and unrelated to bot
    # protection, so there's no reason to make it reorderable.
    merged = None
    try:
        shopify_result = _try_shopify_shortcut(url)
        if shopify_result.get("title") or shopify_result.get("price"):
            merged = shopify_result
            if not _missing_fields(merged, required):
                return merged
    except Exception as e:
        print(f"Shopify shortcut failed for {url}: {e}")

    tried = []
    for tier_key in _resolve_fetch_tier_order():
        runner = _TIER_RUNNERS.get(tier_key)
        if runner is None:
            continue
        tried.append(tier_key)
        result = runner(url)
        if result is None:
            continue
        if result.get("_method") == "failed":
            if merged is None:
                return result
            break
        merged = _merge_tier_results(merged, result)
        if not _missing_fields(merged, required):
            return merged

    outages = list(_tier_outages.get() or [])
    if merged is not None:
        merged["_tried"] = tried
        if outages:
            merged["_unavailable"] = outages
        return merged

    _log_error("fetch", f"no tier could read this page (tried: {', '.join(tried) or 'none'})", url=url, stage="final")
    failed = {"_method": "failed", "_tried": tried}
    if outages:
        failed["_unavailable"] = outages
    return failed


@app.task(bind=True, max_retries=1, time_limit=350, soft_time_limit=320,
          name="tasks.fetch_item_metadata")
@_track_fetch("product_details")
def fetch_item_metadata(self, url: str) -> dict:
    """Multi-tier URL metadata fetch: Shopify JSON → curl_cffi → Byparr → Browserless → Firecrawl → Browserless Cloud."""
    try:
        result = _run_scraping_tiers(url, job_id=self.request.id)
        if result.get("_method") in ("failed", None):
            log_fetch_failure(url, reason=price_health.classify_failure(result), tried=result.get("_tried"),
                              detail=result.get("_error"), **_fetch_context.get())
        log_fetch_attempt(url, result.get("_method", "failed"), **_fetch_context.get())
        return result
    except SoftTimeLimitExceeded:
        _log_error("fetch", "Product details fetch timed out", url=url, stage="final")
        log_fetch_failure(url, reason="timeout", detail="Gave up waiting for the page", **_fetch_context.get())
        log_fetch_attempt(url, "soft_time_limit", **_fetch_context.get())
        return {"_method": "failed", "_error": "soft_time_limit"}
    except Exception as exc:
        _log_error("fetch", f"Product details fetch failed ({type(exc).__name__})", url=url, stage="final")
        log_fetch_failure(url, reason="service_error", detail=type(exc).__name__, **_fetch_context.get())
        log_fetch_attempt(url, "failed", reason="worker_error", **_fetch_context.get())
        raise


@app.task
def check_all_item_prices():
    """Daily task: queue a price check for every watched item that has a URL."""
    from sqlalchemy import text as _text
    db = SessionLocal()

    try:
        rows = db.execute(_text("""
            SELECT i.id, i.url FROM items i
            WHERE i.url IS NOT NULL AND i.url != ''
            AND i.price_paused_at IS NULL
            AND i.id IN (SELECT DISTINCT item_id FROM item_watches)
        """)).fetchall()

        for i, row in enumerate(rows):
            # Stagger dispatch: 10 s between tasks, max 1-hour spread across all items
            scrape_item_price.apply_async(args=[row.id, row.url], countdown=min(i * 10, 3600))

        return {"message": f"Queued price checks for {len(rows)} watched items"}

    finally:
        db.close()


@app.task
def check_unwatch_item_prices():
    """Weekly task: silently refresh prices for items that have a URL but no active watchers.

    These items don't send price-drop alerts — this purely builds PriceHistory so the
    price graph stays current even for unmonitored items.
    """
    from sqlalchemy import text as _text
    db = SessionLocal()
    try:
        rows = db.execute(_text("""
            SELECT i.id, i.url FROM items i
            WHERE i.url IS NOT NULL AND i.url != ''
            AND i.price_paused_at IS NULL
            AND (i.item_type IS NULL OR i.item_type != 'money_goal')
            AND i.id NOT IN (SELECT DISTINCT item_id FROM item_watches)
        """)).fetchall()

        for i, row in enumerate(rows):
            scrape_item_price.apply_async(
                args=[row.id, row.url, False],
                countdown=min(i * 10, 3600),
            )

        return {"message": f"Queued silent price checks for {len(rows)} unwatched items"}
    finally:
        db.close()


@app.task
def send_price_alert(item_id: int, old_price: float, new_price: float):
    """Send email notification to users watching an item when its price drops."""
    from sqlalchemy import text as _text
    from app.core.email_templates import price_drop_email
    from app.services.email_digest import enqueue
    db = SessionLocal()

    try:
        item_row = db.execute(
            _text("SELECT id, title, url, price, currency, wishlist_id FROM items WHERE id = :id"),
            {"id": item_id},
        ).fetchone()
        if not item_row:
            return

        # Get watchers with their user details via JOIN — avoids app.models ORM import
        watchers = db.execute(_text("""
            SELECT u.id, u.email, u.username, u.full_name
            FROM item_watches iw
            JOIN users u ON u.id = iw.user_id
            WHERE iw.item_id = :item_id
            AND u.is_active = true AND u.email IS NOT NULL AND u.email != ''
            AND (iw.target_price IS NULL OR :new_price <= iw.target_price)
        """), {"item_id": item_id, "new_price": new_price}).fetchall()
        if not watchers:
            return

        currency_symbol = "£" if item_row.currency == "GBP" else ("€" if item_row.currency == "EUR" else "$")

        for watcher in watchers:
            mail = price_drop_email(
                name=watcher.full_name or watcher.username,
                title=item_row.title,
                old_price=old_price,
                new_price=new_price,
                currency_symbol=currency_symbol,
                store_url=None,  # Keep external/signed product URLs out of delayed mail.
                wishlist_id=item_row.wishlist_id,
                item_id=item_row.id,
                base_url=_frontend_url(),
            )
            enqueue(db, watcher.id, mail, audience='watcher', item_id=item_id, event_key=f'price-{old_price}-{new_price}')
        db.commit()

    finally:
        db.close()


@app.task
def send_birthday_notifications():
    """Remind group members about a birthday exactly one week before it."""
    db = SessionLocal()

    try:
        from app.models.user import User
        from app.models.group import GroupMember
        from app.core.groups import wishlists_visible_to
        from app.core.email_templates import birthday_email

        today = datetime.utcnow().date()
        upcoming = []
        grouped = {}
        from app.services.email_digest import grouped_mail

        all_users = db.query(User).filter(User.birthday.isnot(None), User.is_active == True).all()

        for user in all_users:
            # Calculate next birthday
            def birthday_in(year):
                try:
                    return user.birthday.replace(year=year)
                except ValueError:  # Feb 29 in a non-leap year
                    return user.birthday.replace(year=year, day=28)
            birthday_this_year = birthday_in(today.year)
            if birthday_this_year < today:
                birthday_this_year = birthday_in(today.year + 1)

            days_until = (birthday_this_year - today).days

            if days_until == BIRTHDAY_REMINDER_DAYS:
                upcoming.append((user, days_until))

        # Send notifications to group members only
        for user, days in upcoming:
            person_name = user.full_name or user.username

            # Find group members who share a group with this user
            person_groups = db.query(GroupMember.group_id).filter(
                GroupMember.user_id == user.id
            ).subquery()

            notify_members = db.query(GroupMember).filter(
                GroupMember.group_id.in_(person_groups),
                GroupMember.user_id != user.id
            ).all()

            notified_user_ids = set()
            for member in notify_members:
                if member.user_id in notified_user_ids:
                    continue
                notified_user_ids.add(member.user_id)
                group_user = member.user
                if group_user and group_user.is_active and group_user.email and group_user.notify_birthday_reminders:
                    wishlists = [
                        (wl.id, wl.name) for wl in wishlists_visible_to(db, user.id, group_user.id)
                    ]
                    mail = birthday_email(person_name, days, wishlists, _frontend_url())
                    grouped.setdefault(group_user.id, (group_user, []))[1].append(mail)

        for user, entries in grouped.values():
            mail = grouped_mail(user.full_name or user.username, 'Upcoming birthdays', entries, _frontend_url())
            send_email.delay(user.email, mail.subject, mail.text, mail.html)

    finally:
        db.close()


@app.task
def send_birthday_setup_prompts():
    """Send a monthly in-app notification to users who haven't set their birthday."""
    db = SessionLocal()
    try:
        from app.models.user import User
        from app.models.notification import Notification
        from sqlalchemy import and_

        cutoff = datetime.utcnow() - timedelta(days=28)
        users_without_birthday = db.query(User).filter(User.birthday.is_(None)).all()

        for user in users_without_birthday:
            # Skip if they already received this prompt within the last 28 days
            recent = db.query(Notification).filter(
                and_(
                    Notification.user_id == user.id,
                    Notification.title == "Add your birthday to GiftGoblin",
                    Notification.created_at >= cutoff,
                )
            ).first()
            if recent:
                continue

            db.add(Notification(
                user_id=user.id,
                title="Add your birthday to GiftGoblin",
                body=(
                    "Let your friends and group members know when your birthday is! "
                    "Adding your birthday allows group members to get timely reminders "
                    "so they can check your wishlist and find the perfect gift. "
                    "You can set it in Settings → Profile."
                ),
                link="/settings",
            ))

        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"send_birthday_setup_prompts error: {exc}")
    finally:
        db.close()


@app.task
def send_list_update_digest():
    """Send a daily digest email to users when their group members add items to wishlists."""
    db = SessionLocal()
    try:
        from app.models.user import User
        from app.models.group import GroupMember
        from app.models.wishlist import Item
        from app.core.groups import wishlists_visible_to
        from app.core.email_templates import DigestEntry, digest_email

        cutoff = datetime.utcnow() - timedelta(hours=24)

        # Only subscribers who opted in
        subscribers = db.query(User).filter(
            User.notify_list_updates_digest == True,
            User.is_active == True
        ).all()

        for subscriber in subscribers:
            # Find users who share at least one group with the subscriber
            subscriber_groups = db.query(GroupMember.group_id).filter(
                GroupMember.user_id == subscriber.id
            ).subquery()

            peer_ids_q = db.query(GroupMember.user_id).filter(
                GroupMember.group_id.in_(subscriber_groups),
                GroupMember.user_id != subscriber.id
            ).distinct().subquery()

            peers = db.query(User).filter(User.id.in_(peer_ids_q)).all()

            entries = []
            for peer in peers:
                peer_name = peer.full_name or peer.username
                for wishlist in wishlists_visible_to(db, peer.id, subscriber.id):
                    new_items = db.query(Item).filter(
                        Item.wishlist_id == wishlist.id,
                        Item.created_at >= cutoff
                    ).count()

                    if new_items > 0:
                        entries.append(DigestEntry(peer_name, wishlist.id, wishlist.name, new_items, 0))

            if not entries:
                continue

            mail = digest_email(subscriber.full_name or subscriber.username, entries, _frontend_url())
            send_email.delay(subscriber.email, mail.subject, mail.text, mail.html)

    finally:
        db.close()


@app.task
def release_expired_reservations():
    """Hourly: make items available again once a reservation has run its 7 days."""
    from app.core.reservations import expire_reservations

    db = SessionLocal()
    try:
        removed = expire_reservations(db)
        if removed:
            print(f"Released {removed} expired reservation(s)")
        return {"released": removed}
    finally:
        db.close()


@app.task
def send_reservation_expiry_warnings():
    """Hourly: warn people the day before a reservation ends, by email and push, following their settings."""
    from app.core.email_templates import wrap
    from app.services.reservation_reminders import send_expiry_warnings

    frontend_url = _frontend_url()
    db = SessionLocal()
    try:
        return send_expiry_warnings(
            db,
            send_email=lambda to, subject, text, html: send_email.delay(to, subject, text, html),
            wrap_html=lambda content: wrap(content, frontend_url),
            frontend_url=frontend_url,
        )
    finally:
        db.close()


@app.task
def send_email(to_email: str, subject: str, body: str, html_body: str | None = None):
    """Send an email using aiosmtplib (async). Sends multipart/alternative when html_body is provided."""
    smtp = _resolve_smtp_config()
    smtp_host = smtp["host"]
    smtp_port = smtp["port"]
    smtp_user = smtp["user"] or None
    smtp_password = smtp["password"] or None
    from_email = smtp["from_email"] or smtp["user"]

    if not smtp_host:
        print("SMTP not configured, skipping email send")
        return {"skipped": True}

    msg = MIMEMultipart("alternative")
    msg['From'] = f"GiftGoblin <{from_email}>"
    msg['To'] = to_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))
    if html_body:
        msg.attach(MIMEText(html_body, 'html'))

    async def _send():
        use_tls = smtp_port == 465
        start_tls = smtp_port != 465

        await aiosmtplib.send(
            msg,
            hostname=smtp_host,
            port=smtp_port,
            username=smtp_user,
            password=smtp_password,
            use_tls=use_tls,
            start_tls=start_tls,
        )

    try:
        asyncio.run(_send())
        return {"success": True}
    except Exception as e:
        print(f"Email sending error: {e}")
        _log_error("notification", f"Email failed to {to_email}: {e}", subject=subject)
        return {"error": str(e)}


_DEAD_LINK_STATUSES = (404, 410)
_LINK_RECHECK_DAYS = 7


def _recently_priced(item, now) -> bool:
    """True when the item's page gave a price in the last week, which proves the link works."""
    checked = item.last_price_check
    if item.scraping_error is not None or checked is None:
        return False
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=timezone.utc)
    return now - checked <= timedelta(days=_LINK_RECHECK_DAYS)


def _check_link(url: str) -> str:
    """Return "ok", "broken" or "unverified"."""
    return _inspect_link(url)[0]


def _inspect_link(url: str) -> tuple:
    """Return (verdict, reason). The verdict is "ok", "broken" or "unverified".

    Only a missing page (404 or 410) or a domain that no longer resolves counts as broken,
    with reason "page_missing" or "site_gone". Bot blocks, rate limits, timeouts and server
    errors cannot say whether the link works."""
    from curl_cffi import requests as _cffi

    headers = {"User-Agent": _FETCH_HEADERS["User-Agent"]}
    for method in ("head", "get"):
        try:
            response = getattr(_cffi, method)(url, impersonate="chrome131", allow_redirects=True,
                                              timeout=10.0, headers=headers)
        except Exception as exc:
            if "resolve host" in str(exc).lower():
                return "broken", "site_gone"
            continue
        if response.status_code < 400:
            return "ok", None
        if method == "get" and response.status_code in _DEAD_LINK_STATUSES:
            return "broken", "page_missing"
    return "unverified", None


def _has_manual_details(item) -> bool:
    """True when the item already carries a price, picture or description, so there is nothing left to fetch."""
    return item.price is not None or bool((item.image_url or "").strip()) or bool((item.description or "").strip())


@app.task
def check_item_urls():
    """Monthly task: confirm item links still open and tell owners about items whose details cannot be fetched."""
    from collections import defaultdict
    from app.core.email_templates import BrokenLink
    from app.models.wishlist import Item

    db = SessionLocal()
    try:
        items = db.query(Item).filter(Item.url.isnot(None), Item.url != '').all()
        broken_by_owner: dict = defaultdict(list)

        now = datetime.now(timezone.utc)
        for item in items:
            verdict, reason = ("ok", None) if _recently_priced(item, now) else _inspect_link(item.url)
            item.url_status = None if verdict == "unverified" else verdict
            item.url_last_checked = datetime.utcnow()

            if item.url_status == 'broken' and not _has_manual_details(item):
                broken_by_owner[item.owner_id].append(
                    (BrokenLink(item.title, reason or "page_missing", item.id, item.wishlist_id), item.wishlist_id)
                )

        db.commit()

        # Notify owners with broken URLs
        from app.core.email_templates import broken_links_email
        from app.models.user import User
        for owner_id, broken in broken_by_owner.items():
            owner = db.query(User).filter(User.id == owner_id).first()
            if owner and owner.email:
                wishlist_ids = {wishlist_id for _, wishlist_id in broken}
                mail = broken_links_email(
                    owner.full_name or owner.username,
                    [entry for entry, _ in broken],
                    next(iter(wishlist_ids)) if len(wishlist_ids) == 1 else None,
                    _frontend_url(),
                )
                send_email.delay(owner.email, mail.subject, mail.text, mail.html)

        return {"checked": len(items), "broken": sum(len(v) for v in broken_by_owner.values())}
    finally:
        db.close()
