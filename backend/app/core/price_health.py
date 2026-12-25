DEFAULT_WARN_AFTER = 3
DEFAULT_PAUSE_AFTER = 7
MAX_THRESHOLD = 60

REASONS = {
    "page_gone": (
        "The page no longer exists",
        "The store says this page cannot be found, so the link has probably changed or the product has been removed.",
    ),
    "blocked": (
        "The store is blocking us",
        "The store did not let GiftGoblin read the page, or it is not responding. Large retailers often do this.",
    ),
    "no_price": (
        "The page loads but shows no price",
        "GiftGoblin can open the page but cannot find a price on it. The product may be out of stock "
        "or the store may have changed how the page is laid out.",
    ),
    "timeout": (
        "The page took too long to load",
        "The store was too slow to answer before GiftGoblin gave up.",
    ),
    "service_error": (
        "GiftGoblin's price checker had a problem",
        "Something went wrong on our side while checking this page. It is not caused by the store.",
    ),
    "checker_unavailable": (
        "Price checking is temporarily unavailable",
        "The service GiftGoblin uses to read difficult pages is not accepting requests right now. "
        "This is not caused by the store or your link, and it does not count against this item. "
        "It will be tried again automatically.",
    ),
}

UNKNOWN_REASON = (
    "Price checks are failing",
    "GiftGoblin could not read a price from this page.",
)


def reason_label(code) -> str:
    return REASONS.get(code, UNKNOWN_REASON)[0]


def reason_help(code) -> str:
    return REASONS.get(code, UNKNOWN_REASON)[1]


def classify_failure(result=None, *, timed_out: bool = False, errored: bool = False) -> str:
    if timed_out:
        return "timeout"
    if errored:
        return "service_error"
    result = result or {}
    error = str(result.get("_error") or "")
    if error == "soft_time_limit":
        return "timeout"
    if error.startswith("HTTP 404") or error.startswith("HTTP 410"):
        return "page_gone"
    if result.get("_unavailable"):
        return "checker_unavailable"
    if result.get("_method") in (None, "failed"):
        return "blocked"
    return "no_price"


def counts_against_item(reason) -> bool:
    return reason != "checker_unavailable"


def thresholds(warn_after, pause_after) -> tuple:
    try:
        warn = int(warn_after)
        pause = int(pause_after)
    except (TypeError, ValueError):
        return DEFAULT_WARN_AFTER, DEFAULT_PAUSE_AFTER
    if not 1 <= warn < pause <= MAX_THRESHOLD:
        return DEFAULT_WARN_AFTER, DEFAULT_PAUSE_AFTER
    return warn, pause


def reset_price_health(item) -> None:
    item.price_fail_count = 0
    item.price_fail_reason = None
    item.price_fail_since = None
    item.price_warned_at = None
    item.price_paused_at = None
