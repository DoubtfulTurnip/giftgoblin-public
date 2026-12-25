import httpx

from app.core.app_settings import FETCH_TIER_TEST_GROUPS

_TIMEOUT = httpx.Timeout(8.0, connect=5.0)
# Byparr/Trawl compatibility is inconsistent for FlareSolverr's optional session-management
# commands (sessions.list, sessions.create) — some implementations only support request.get,
# which is also the only command the real fetch tier ever issues (see
# worker/tasks.py's scrape_metadata_with_byparr). Testing with anything else risks a false
# failure against a server that would work fine for real scrapes. A longer timeout than the
# other tiers' tests since spinning up a fresh browser session can be slow.
_BYPARR_TIMEOUT = httpx.Timeout(20.0, connect=5.0)


async def _test_byparr(url: str, _secret: str | None) -> dict:
    """request.get against a small, fast page — the same command the real fetch tier uses."""
    async with httpx.AsyncClient(timeout=_BYPARR_TIMEOUT) as client:
        resp = await client.post(f"{url}/v1", json={
            "cmd": "request.get",
            "url": "https://example.com",
            "maxTimeout": 15000,
        })
    if resp.status_code != 200:
        return {"ok": False, "detail": f"HTTP {resp.status_code}"}
    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "detail": "Server did not return valid JSON — is this a FlareSolverr-compatible endpoint?"}
    if not isinstance(data, dict):
        return {"ok": False, "detail": "Unexpected response shape from server"}
    if data.get("status") != "ok":
        return {"ok": False, "detail": data.get("message") or "Unexpected response from server"}
    return {"ok": True, "detail": "FlareSolverr-compatible endpoint responded OK"}


async def _test_browserless(url: str, secret: str | None) -> dict:
    """/content is the same endpoint the real fetch tier uses (see worker/tasks.py's
    scrape_metadata_with_browserless) — rendering inline HTML instead of navigating to a URL
    keeps this cheap and avoids depending on an external site being reachable."""
    params = {"token": secret} if secret else None
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(f"{url}/content", params=params, json={"html": "<html></html>"})
    if resp.status_code == 401:
        return {"ok": False, "detail": "Unauthorized — check the token"}
    if resp.status_code != 200:
        return {"ok": False, "detail": f"HTTP {resp.status_code}"}
    return {"ok": True, "detail": "Browserless responded OK"}


async def _test_browserless_cloud(url: str, secret: str | None) -> dict:
    """Same tiny /content call as the self-hosted test, but a hosted account needs a token and
    no proxy is requested, so a test never spends proxy bandwidth."""
    if not secret:
        return {"ok": False, "detail": "A token is required for Browserless Cloud"}
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(f"{url}/content", params={"token": secret}, json={"html": "<html></html>"})
    if resp.status_code in (401, 403):
        return {"ok": False, "detail": "Unauthorized. Check the token, and that the plan still has units left"}
    if resp.status_code == 402:
        return {"ok": False, "detail": "The plan has no units left. Check usage in your Browserless account"}
    if resp.status_code == 429:
        return {"ok": False, "detail": "Too many browsers running at once, or the plan is out of units. Wait a minute and test again, then check usage in your Browserless account"}
    if resp.status_code != 200:
        return {"ok": False, "detail": f"HTTP {resp.status_code}"}
    return {"ok": True, "detail": "Browserless Cloud responded OK"}


async def _test_firecrawl(url: str, secret: str | None) -> dict:
    """Probe current readiness, falling back only when the route is absent."""
    headers = {"Authorization": f"Bearer {secret}"} if secret else None
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
        resp = await client.get(f"{url}/health/readiness", headers=headers)
        if resp.status_code == 404:
            resp = await client.get(f"{url}/v0/health/readiness", headers=headers)
    if resp.status_code == 401:
        return {"ok": False, "detail": "Unauthorized — check the API key"}
    if resp.status_code != 200:
        return {"ok": False, "detail": f"HTTP {resp.status_code}"}
    return {"ok": True, "detail": "Firecrawl readiness responded OK (scraping not tested)"}


_TESTERS = {
    "byparr": _test_byparr,
    "browserless": _test_browserless,
    "browserless_cloud": _test_browserless_cloud,
    "firecrawl": _test_firecrawl,
}


async def check_fetch_tier_connection(group: str, url: str, secret: str | None) -> dict:
    """Try to reach a fetch-tier service with the given (possibly unsaved) URL/secret.

    Runs from the backend, since that's what actually has network access to these
    services — the browser generally can't reach LAN-only endpoints directly.
    """
    if group not in FETCH_TIER_TEST_GROUPS:
        return {"ok": False, "detail": f"Unknown fetch tier: {group}"}

    url = (url or "").strip().rstrip("/")
    if not url:
        return {"ok": False, "detail": "URL is required"}

    tester = _TESTERS[group]
    try:
        return await tester(url, (secret or "").strip() or None)
    except httpx.TimeoutException:
        return {"ok": False, "detail": "Request timed out"}
    except httpx.RequestError as e:
        return {"ok": False, "detail": f"Connection failed: {e}"}
