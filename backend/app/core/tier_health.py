import json
import os
import time

import redis

LONG_PAUSE_STATUSES = (401, 402)
SHORT_PAUSE_STATUSES = (403, 429)
UNAVAILABLE_STATUSES = LONG_PAUSE_STATUSES + SHORT_PAUSE_STATUSES

LONG_COOLDOWN_SECONDS = 6 * 3600
SHORT_COOLDOWN_SECONDS = 10 * 60
MAX_COOLDOWN_SECONDS = 6 * 3600
STRIKE_WINDOW_SECONDS = 24 * 3600
NOTICE_WINDOW_SECONDS = 24 * 3600
CALL_COUNTER_SECONDS = 40 * 86400


class TierUnavailable(RuntimeError):
    """A paid fetch tier refused the request because of the account, not the page.

    Covers a rejected token, an exhausted plan and a concurrency limit. None of these says
    anything about the shop, so they must never count against an item's price watch."""

    def __init__(self, label: str, status: int, detail: str = ""):
        self.label = label
        self.status = status
        self.detail = detail
        suffix = f": {detail}" if detail else ""
        super().__init__(f"{label} request failed: HTTP {status}{suffix}")


def is_unavailable_status(status) -> bool:
    return status in UNAVAILABLE_STATUSES


def explain(status: int) -> str:
    if status in LONG_PAUSE_STATUSES:
        return (
            f"The service refused the request (HTTP {status}). The token may be wrong or revoked, "
            "or the plan has run out of units."
        )
    return (
        f"The service is rejecting requests (HTTP {status}). On a free plan this usually means the monthly "
        "units are used up or too many browsers are running at once."
    )


def _client():
    return redis.Redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"),
                                decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def _key(tier: str, name: str) -> str:
    return f"gg:tier:{tier}:{name}"


def _month_key(tier: str, now: float | None = None) -> str:
    return _key(tier, "calls:" + time.strftime("%Y%m", time.gmtime(now if now is not None else time.time())))


def cooldown_seconds(status: int, strikes: int) -> int:
    if status in LONG_PAUSE_STATUSES:
        return LONG_COOLDOWN_SECONDS
    return min(MAX_COOLDOWN_SECONDS, SHORT_COOLDOWN_SECONDS * 2 ** max(strikes - 1, 0))


def unavailable_for(tier: str) -> dict | None:
    """The active pause for this tier, or None. A Redis outage never blocks a fetch."""
    try:
        with _client() as client:
            raw = client.get(_key(tier, "down"))
            ttl = client.ttl(_key(tier, "down")) if raw else 0
    except Exception:
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    data["resume_at"] = time.time() + max(int(ttl or 0), 0)
    return data


def trip(tier: str, label: str, status: int) -> bool:
    """Pause the tier and return True once per outage, across cooldowns and workers."""
    down_key, strikes_key, notice_key = (_key(tier, name) for name in ("down", "strikes", "notice"))

    def pause(pipe):
        strikes = int(pipe.get(strikes_key) or 0) + 1
        already_notified = bool(pipe.get(notice_key))
        payload = json.dumps({"label": label, "status": status, "reason": explain(status),
                              "since": time.time()})
        pipe.multi()
        pipe.set(strikes_key, strikes, ex=STRIKE_WINDOW_SECONDS)
        pipe.set(down_key, payload, ex=cooldown_seconds(status, strikes))
        # Reuse the legacy key and remove its expiry if an alert was already queued.
        pipe.set(notice_key, "1")
        return not already_notified

    try:
        with _client() as client:
            return client.transaction(pause, strikes_key, notice_key, value_from_callable=True)
    except (redis.RedisError, ValueError):
        return False


def recover(tier: str, started_at: float) -> bool:
    """End an outage after a successful request and claim its recovery notification."""
    down_key, notice_key = (_key(tier, name) for name in ("down", "notice"))

    def clear(pipe):
        down = pipe.get(down_key)
        if down and json.loads(down)["since"] >= started_at:
            # A newer failure paused the tier while this request was in flight.
            return False
        already_notified = bool(pipe.get(notice_key))
        pipe.multi()
        pipe.delete(down_key, notice_key, _key(tier, "strikes"), _key(tier, "limit_noted"))
        return already_notified

    try:
        with _client() as client:
            return client.transaction(clear, down_key, notice_key, value_from_callable=True)
    except (redis.RedisError, ValueError, KeyError):
        return False


def calls_this_month(tier: str) -> int:
    try:
        with _client() as client:
            return int(client.get(_month_key(tier)) or 0)
    except Exception:
        return 0


def record_call(tier: str) -> None:
    try:
        with _client() as client:
            client.incr(_month_key(tier))
            client.expire(_month_key(tier), CALL_COUNTER_SECONDS)
    except Exception:
        pass


def limit_reached(tier: str, limit: int) -> bool:
    return limit > 0 and calls_this_month(tier) >= limit


def claim_notice(tier: str, name: str) -> bool:
    """Claim a rate-limited operational log message."""
    try:
        with _client() as client:
            return bool(client.set(_key(tier, name), "1", nx=True, ex=NOTICE_WINDOW_SECONDS))
    except Exception:
        return False


def parse_limit(value) -> int:
    try:
        number = int(str(value or "").strip())
    except ValueError:
        return 0
    return number if number > 0 else 0


def status(tier: str, limit: int = 0) -> dict:
    down = unavailable_for(tier)
    used = calls_this_month(tier)
    capped = limit_reached(tier, limit)
    state = "paused" if down else ("limit_reached" if capped else "ok")
    return {
        "state": state,
        "reason": down["reason"] if down else (
            "The monthly fetch limit set in GiftGoblin has been reached. Fetches resume next month." if capped else None
        ),
        "status_code": down["status"] if down else None,
        "since": down["since"] if down else None,
        "resume_at": down["resume_at"] if down else None,
        "calls_this_month": used,
        "monthly_limit": limit or None,
    }
