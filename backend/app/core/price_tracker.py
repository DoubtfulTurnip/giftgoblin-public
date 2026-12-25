from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence, Tuple

SPARKLINE_DAYS = 90
SPARKLINE_MAX_POINTS = 30
RECENT_DROP_DAYS = 7
NEAR_LOWEST_FACTOR = 1.05

Row = Tuple[float, datetime]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def downsample(points: Sequence[Row], max_points: int = SPARKLINE_MAX_POINTS) -> list:
    """Evenly thin a series to at most max_points, always keeping the first and last."""
    n = len(points)
    if n <= max_points:
        return list(points)
    step = (n - 1) / (max_points - 1)
    indices = sorted({round(i * step) for i in range(max_points)} | {0, n - 1})
    return [points[i] for i in indices]


def summarise_history(rows: Sequence[Row], now: Optional[datetime] = None) -> dict:
    """Summarise an item's price history. rows must be (price, recorded_at), oldest first."""
    now = _aware(now or datetime.now(timezone.utc))
    rows = [(price, _aware(at)) for price, at in rows]

    if not rows:
        return {
            "check_count": 0,
            "first_price": None,
            "first_recorded_at": None,
            "lowest_price": None,
            "lowest_at": None,
            "highest_price": None,
            "change_since_first_pct": None,
            "last_change_pct": None,
            "last_change_at": None,
            "sparkline": [],
        }

    current, _ = rows[-1]
    first_price, first_at = rows[0]
    lowest_price, lowest_at = min(rows, key=lambda r: (r[0], r[1]))
    highest_price = max(price for price, _ in rows)

    last_change_pct = None
    last_change_at = None
    run_start = len(rows) - 1
    while run_start > 0 and rows[run_start - 1][0] == current:
        run_start -= 1
    if run_start > 0:
        previous = rows[run_start - 1][0]
        if previous:
            last_change_pct = round((current - previous) / previous * 100, 1)
            last_change_at = rows[run_start][1]

    change_since_first_pct = None
    if first_price:
        change_since_first_pct = round((current - first_price) / first_price * 100, 1)

    window = [r for r in rows if r[1] >= now - timedelta(days=SPARKLINE_DAYS)]
    if len(window) < 2:
        window = rows[-SPARKLINE_MAX_POINTS:]

    return {
        "check_count": len(rows),
        "first_price": first_price,
        "first_recorded_at": first_at,
        "lowest_price": lowest_price,
        "lowest_at": lowest_at,
        "highest_price": highest_price,
        "change_since_first_pct": change_since_first_pct,
        "last_change_pct": last_change_pct,
        "last_change_at": last_change_at,
        "sparkline": downsample(window),
    }


def is_recent_drop(summary: dict, now: Optional[datetime] = None) -> bool:
    now = _aware(now or datetime.now(timezone.utc))
    at = summary["last_change_at"]
    pct = summary["last_change_pct"]
    return bool(at and pct is not None and pct < 0 and at >= now - timedelta(days=RECENT_DROP_DAYS))


def lowest_flags(price: Optional[float], summary: dict) -> Tuple[bool, bool]:
    """Return (is_lowest, near_lowest). Both need at least two checks and a price that has varied."""
    lowest = summary["lowest_price"]
    if price is None or lowest is None or summary["check_count"] < 2:
        return False, False
    if summary["highest_price"] <= lowest:
        return False, False
    return price <= lowest, price <= lowest * NEAR_LOWEST_FACTOR
