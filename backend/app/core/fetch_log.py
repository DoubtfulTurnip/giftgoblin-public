import json
import os
import time

import redis

RETENTION_SECONDS = 7 * 86400
FETCH_FAILURE_METHODS = {"failed", "soft_time_limit", "queue_failed", None}


def _client():
    return redis.Redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379/0"),
                                decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def _record(key: str, limit: int, entry: dict) -> None:
    try:
        with _client() as client, client.pipeline() as pipe:
            pipe.lpush(key, json.dumps({"ts": time.time(), **entry}))
            pipe.ltrim(key, 0, limit - 1)
            pipe.expire(key, RETENTION_SECONDS)
            pipe.execute()
    except Exception:
        # A diagnostic write must not change the result of the work being logged.
        pass


def log_worker_error(category: str, message: str, **ctx) -> None:
    _record(f"gg:errors:{category}", 100, {"msg": message, **ctx})


def log_fetch_error(message: str, **ctx) -> None:
    log_worker_error("fetch", message, **ctx)


def log_fetch_attempt(url: str, method: str | None, *, success: bool | None = None, **ctx) -> None:
    _record("gg:fetch_log", 200, {"url": url, "method": method,
                                "success": method not in FETCH_FAILURE_METHODS if success is None else success,
                                **ctx})


def log_fetch_failure(url: str, *, reason: str, tried=None, detail=None, **ctx) -> None:
    _record("gg:fetch_failures", 500, {"url": url, "reason": reason, "tried": list(tried or []),
                                       "detail": detail, **ctx})


def recent_activity(rows: list[str]) -> list[dict]:
    cutoff = time.time() - RETENTION_SECONDS
    return [entry for row in rows if (entry := json.loads(row))["ts"] >= cutoff]
