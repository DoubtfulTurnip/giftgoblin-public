import time
from typing import Optional

import httpx

# Module-level cache: {base_currency: (rates_dict, timestamp)}
_rates_cache: dict[str, tuple[dict, float]] = {}
_CACHE_TTL = 3600  # 1 hour


async def get_exchange_rates(base: str) -> Optional[dict[str, float]]:
    """Fetch exchange rates for a given base currency, with 1-hour caching."""
    base = base.upper()
    cached = _rates_cache.get(base)
    if cached and (time.time() - cached[1]) < _CACHE_TTL:
        return cached[0]

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"https://open.er-api.com/v6/latest/{base}"
            )
            response.raise_for_status()
            data = response.json()
            rates = data.get("rates", {})
            if rates:
                _rates_cache[base] = (rates, time.time())
                return rates
    except Exception:
        pass

    return None


def convert_price(
    amount: float,
    from_currency: str,
    to_currency: str,
    rates: dict[str, float],
) -> Optional[float]:
    """Convert amount from from_currency to to_currency using pre-fetched rates.

    rates must be relative to from_currency as base.
    Returns None if conversion is not possible.
    """
    to_currency = to_currency.upper()
    rate = rates.get(to_currency)
    if rate is None:
        return None
    return round(amount * rate, 2)
