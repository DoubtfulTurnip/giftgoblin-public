from urllib.parse import urlparse
from fastapi import HTTPException


def validate_safe_url(url: str | None) -> str | None:
    """Reject URLs whose scheme is not http or https (blocks javascript:, data:, etc.)."""
    if url is None:
        return None
    try:
        parsed = urlparse(url)
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid URL")
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=422, detail="URL must use http or https")
    return url
