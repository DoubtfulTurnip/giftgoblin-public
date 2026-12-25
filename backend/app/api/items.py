import ipaddress
import json
import os
import re
import urllib.parse
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from celery import Celery as _Celery
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.groups import shares_group
from app.core.limiter import limiter
from app.core.reservations import RESERVATION_DAYS, iso as _iso, new_expiry
from app.core.price_tracker import is_recent_drop, lowest_flags, summarise_history
from app.core.security import get_current_user
import logging
from uuid import uuid4

from app.core.fetch_log import log_fetch_attempt, log_fetch_error
from app.core.validators import validate_safe_url
from app.models.user import User
from app.models.wishlist import Item, ItemReservation, ItemWatch, MoneyContribution, PriceHistory, Purchase, SharedList, WishList
from app.core.price_health import reset_price_health

# ---------------------------------------------------------------------------
# Celery client — used to submit fetch_item_metadata tasks to the worker
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

_celery_app = _Celery("tasks", broker=os.getenv("REDIS_URL", "redis://redis:6379/0"))
_celery_app.conf.result_backend = os.getenv("REDIS_URL", "redis://redis:6379/0")


def _sanitize_price(raw) -> Optional[float]:
    """Normalize a price value from user input.
    Accepts floats, ints, or strings like '$1,234.56', '€ 12.99', '1.234,56' (EU format).
    Returns a float or None.
    """
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if raw > 0 else None
    # String handling
    s = str(raw).strip()
    if not s:
        return None
    # Detect EU decimal format: 1.234,56 → contains comma as decimal separator
    # Heuristic: if there's a comma after digits and ≤2 digits after it, treat comma as decimal
    eu_pattern = re.match(r'^[\D]*(\d{1,3}(?:\.\d{3})*),(\d{1,2})$', s.replace(' ', ''))
    if eu_pattern:
        s = eu_pattern.group(1).replace('.', '') + '.' + eu_pattern.group(2)
    else:
        # Strip thousands separators and currency symbols; keep digits and decimal point
        s = re.sub(r'[^\d.]', '', s)
    try:
        val = float(s)
        return val if val > 0 else None
    except (ValueError, TypeError):
        return None


def _is_safe_url(url: str) -> bool:
    """Block SSRF attempts: only allow http/https to public internet hosts."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            return False
        host = parsed.hostname or ''
        if not host:
            return False
        # Block known internal hostnames (comprehensive list)
        _blocked_hosts = {
            'localhost', 'metadata.google.internal',
            'metadata.google', 'computemetadata',
            '0.0.0.0',
        }
        if host.lower() in _blocked_hosts:
            return False
        # Block hostnames ending with .internal, .local, .localhost
        if host.lower().endswith(('.internal', '.local', '.localhost', '.localdomain')):
            return False
        # Try to parse as IP — block private/loopback/link-local/reserved ranges
        try:
            # Handle IPv6 zone IDs (e.g. fe80::1%eth0)
            ip = ipaddress.ip_address(host.split('%')[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
                return False
            # Block IPv4-mapped IPv6 addresses (::ffff:127.0.0.1 etc)
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                mapped = ip.ipv4_mapped
                if mapped.is_private or mapped.is_loopback or mapped.is_link_local:
                    return False
            return True
        except ValueError:
            pass  # It's a hostname — pass through (DNS rebinding mitigated by redirect check)
        return True
    except Exception:
        return False


def _is_safe_resolved_ip(ip_str: str) -> bool:
    """Check a resolved IP address is safe (used to guard redirect targets)."""
    try:
        ip = ipaddress.ip_address(ip_str)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
            return False
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            mapped = ip.ipv4_mapped
            if mapped.is_private or mapped.is_loopback or mapped.is_link_local:
                return False
        return True
    except ValueError:
        return False

router = APIRouter()


class FetchUrlRequest(BaseModel):
    url: str


def _clean_amazon_url(url: str) -> str:
    """For Amazon URLs, strip everything down to the canonical /dp/ASIN form.
    Referral tags, tracking params, and affiliate codes all trigger bot detection."""
    from urllib.parse import urlparse, urlunparse
    import re
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or '').lower()
        if 'amazon.' not in host:
            return url
        # Extract ASIN from /dp/ASIN or /gp/product/ASIN paths
        m = re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})', parsed.path)
        if m:
            asin = m.group(1)
            # Return the clean canonical URL with no query string
            return urlunparse((parsed.scheme, parsed.netloc, f'/dp/{asin}', '', '', ''))
        # No ASIN found — strip all tracking/affiliate params, keep only th (variant selector)
        from urllib.parse import parse_qs, urlencode
        keep = {'th'}
        params = {k: v for k, v in parse_qs(parsed.query, keep_blank_values=True).items() if k in keep}
        return urlunparse(parsed._replace(query=urlencode(params, doseq=True)))
    except Exception:
        return url


def _infer_currency_from_url(url: str) -> str | None:
    """Infer ISO 4217 currency from URL domain TLD as a last resort."""
    domain_map = [
        ('.co.nz', 'NZD'), ('.nz', 'NZD'),
        ('.com.au', 'AUD'), ('.net.au', 'AUD'), ('.org.au', 'AUD'), ('.au', 'AUD'),
        ('.co.uk', 'GBP'), ('.org.uk', 'GBP'), ('.uk', 'GBP'),
        ('.ca', 'CAD'),
        ('.de', 'EUR'), ('.fr', 'EUR'), ('.it', 'EUR'), ('.es', 'EUR'),
        ('.nl', 'EUR'), ('.be', 'EUR'), ('.at', 'EUR'), ('.pt', 'EUR'),
        ('.jp', 'JPY'),
        ('.sg', 'SGD'),
        ('.in', 'INR'),
        ('.za', 'ZAR'),
        ('.ch', 'CHF'),
        ('.se', 'SEK'),
        ('.no', 'NOK'),
        ('.dk', 'DKK'),
        ('.br', 'BRL'),
        ('.ae', 'AED'),
        ('.mx', 'MXN'),
        ('.hk', 'HKD'),
        ('.kr', 'KRW'),
    ]
    try:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ''
        host = host.lower()
        for suffix, currency in domain_map:
            if host.endswith(suffix):
                return currency
    except Exception:
        pass
    return None


async def _fetch_url_metadata_unused(url: str) -> dict:  # kept for reference only — logic moved to worker
    """Scrape Open Graph tags, JSON-LD, and common CSS selectors from a URL to extract item metadata."""
    result = {"title": None, "description": None, "image_url": None, "price": None, "currency": None}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-AU,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }

    url = _clean_amazon_url(url)

    async def _safe_redirect_hook(response):
        """Validate each redirect target before following — prevents SSRF via open redirects."""
        if response.is_redirect:
            location = response.headers.get("location", "")
            if location and not _is_safe_url(location):
                raise HTTPException(status_code=400, detail="Redirect to disallowed URL blocked.")

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=15.0,
        event_hooks={"response": [_safe_redirect_hook]},
        max_redirects=5,
    ) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        # Detect actual CAPTCHA / bot-check page (not just the word appearing in scripts)
        if response.status_code == 200:
            _soup_check = BeautifulSoup(response.text, "lxml")
            _is_captcha = bool(
                _soup_check.select_one('form[action*="validateCaptcha"]')
                or _soup_check.select_one('input[name="field-keywords"]')
            ) and not _soup_check.select_one('#productTitle, #dp, #title')
            if _is_captcha:
                raise HTTPException(status_code=503, detail="The retailer's website returned a bot-check page. Try again in a moment or paste the details manually.")

    soup = BeautifulSoup(response.text, "lxml")

    # 1. Try JSON-LD structured data (most reliable for product pages)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            # Handle both single object and array
            items = data if isinstance(data, list) else [data]
            for item in items:
                if item.get("@type") in ("Product", "product"):
                    result["title"] = result["title"] or item.get("name")
                    result["description"] = result["description"] or item.get("description")
                    img = item.get("image")
                    if img and not result["image_url"]:
                        result["image_url"] = img[0] if isinstance(img, list) else img
                    offers = item.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}
                    if offers:
                        if not result["price"]:
                            try:
                                result["price"] = float(offers.get("price", 0)) or None
                            except (ValueError, TypeError):
                                pass
                        result["currency"] = result["currency"] or offers.get("priceCurrency")
                    break
        except (json.JSONDecodeError, AttributeError, IndexError):
            continue

    # 2. Open Graph tags as fallback/supplement
    def og(prop: str):
        tag = soup.find("meta", property=f"og:{prop}") or soup.find("meta", attrs={"name": f"og:{prop}"})
        return tag.get("content") if tag else None

    result["title"] = result["title"] or og("title")
    result["image_url"] = result["image_url"] or og("image")

    # 2a. Amazon-specific description extraction (OG description is too short on Amazon)
    if not result["description"] and 'amazon.' in url.lower():
        for _desc_sel in [
            '#bookDescription_feature_div',   # books
            '#productDescription',            # general products
            '#feature-bullets',               # bullet-point features
            '#editorialReviews_feature_div',  # editorial reviews
            '#aplus',                         # A+ brand content
        ]:
            _el = soup.select_one(_desc_sel)
            if _el:
                _text = _el.get_text(separator=' ', strip=True)
                _text = re.sub(r'\s{2,}', ' ', _text).strip()
                if len(_text) > 20:
                    result["description"] = _text
                    break

    result["description"] = result["description"] or og("description")
    if not result["price"]:
        raw_price = og("price:amount")
        if raw_price:
            try:
                result["price"] = float(re.sub(r"[^\d.]", "", raw_price)) or None
            except ValueError:
                pass
    result["currency"] = result["currency"] or og("price:currency")

    # 2b. CSS selector fallback for price — broad set covering many retailers
    if not result["price"]:
        _from_host = (url or '').lower()
        _price_selectors_general = [
            # Schema.org itemprop
            "[itemprop='price']",
            "[itemprop='offerPrice']",
            # Garmin
            ".price__current",
            ".product-price__amount",
            ".product__price",
            ".garmin-price",
            # Generic common patterns
            ".price-current",
            ".current-price",
            ".sale-price",
            ".offer-price",
            ".product-price",
            ".pdp-price",
            ".product__current-price",
            ".price--sale",
            ".price--regular",
            ".price-box .price",
            "#product-price",
            "#productPrice",
            ".price-characteristic",  # AU retailers
            ".price__sale",
            ".price__regular",
            # Amazon-specific
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            "span[data-a-color='price'] span.a-offscreen",
        ]

        if 'amazon.' in _from_host:
            # For Amazon: iterate all a-offscreen spans and pick the first non-empty one
            for _sp in soup.select("span.a-offscreen"):
                _txt = _sp.get_text(strip=True).replace('\xa0', ' ')
                if _txt:
                    _cleaned = re.sub(r"[^\d.]", "", _txt)
                    if not result["currency"]:
                        _cur_match = re.match(r'^([A-Z]{3})\s', _txt)
                        if _cur_match:
                            result["currency"] = _cur_match.group(1)
                    try:
                        _val = float(_cleaned)
                        if _val > 0:
                            result["price"] = _val
                            break
                    except ValueError:
                        pass
        else:
            for _sel in _price_selectors_general:
                price_el = soup.select_one(_sel)
                if price_el:
                    # Check 'content' attribute first (used by itemprop="price")
                    raw = price_el.get("content") or price_el.get_text(strip=True).replace('\xa0', ' ')
                    # Extract optional currency symbol/code before cleaning
                    if not result["currency"]:
                        _cur_match = re.match(r'^([A-Z]{3})\s', raw)
                        if _cur_match:
                            result["currency"] = _cur_match.group(1)
                    cleaned = re.sub(r"[^\d.]", "", raw)
                    try:
                        val = float(cleaned)
                        if val > 0:
                            result["price"] = val
                            break
                    except ValueError:
                        pass

    # 3. Title fallback: <h1> then page <title>
    if not result["title"]:
        h1 = soup.find("h1")
        if h1:
            _h1_text = h1.get_text(separator=' ', strip=True)
            if len(_h1_text) > 3:
                result["title"] = re.sub(r'\s{2,}', ' ', _h1_text)[:200]
    if not result["title"] and soup.title:
        _page_title = soup.title.string.strip() if soup.title.string else None
        if _page_title:
            # Strip common site-name suffixes like " | Garmin" or " - Shop"
            _page_title = re.split(r'\s*[\|–—-]\s*[A-Z]', _page_title)[0].strip()
            result["title"] = _page_title or None

    # 3a. Image fallback: first large og:image or first product image
    if not result["image_url"]:
        for _img_sel in ["[itemprop='image']", ".product-image img", ".product__image img",
                         ".pdp-image img", "#product-image img"]:
            _img_el = soup.select_one(_img_sel)
            if _img_el:
                _src = _img_el.get("src") or _img_el.get("data-src") or _img_el.get("data-lazy-src")
                if _src and _src.startswith("http"):
                    result["image_url"] = _src
                    break

    # Trim description to reasonable length
    if result["description"] and len(result["description"]) > 500:
        result["description"] = result["description"][:500].rsplit(" ", 1)[0] + "…"

    # 4. Domain TLD fallback for currency (e.g. pbtech.co.nz → NZD)
    if not result["currency"]:
        result["currency"] = _infer_currency_from_url(url)

    cleaned = {k: v for k, v in result.items() if v is not None}

    # 5. Warn if we got very little — title only or nothing at all
    if not cleaned.get("price") and not cleaned.get("description") and not cleaned.get("image_url"):
        if cleaned.get("title"):
            cleaned["_warning"] = (
                "Only the product title could be extracted from this page. "
                "The site may use JavaScript rendering or bot protection — "
                "please fill in price and other details manually."
            )
        else:
            cleaned["_warning"] = (
                "No product details could be extracted from this page. "
                "The site may use JavaScript rendering or block automated access. "
                "Please fill in all details manually."
            )

    return cleaned


@router.post("/fetch-url")
@limiter.limit("20/minute")
async def fetch_url_metadata(
    request: Request,
    body: FetchUrlRequest,
    current_user: User = Depends(get_current_user),
):
    """Submit a URL metadata fetch job to the Celery worker. Returns job_id immediately."""
    if not _is_safe_url(body.url):
        raise HTTPException(status_code=400, detail="Invalid or disallowed URL. Only public http/https URLs are supported.")
    try:
        task = _celery_app.send_task("tasks.fetch_item_metadata", args=[body.url])
    except Exception as exc:
        logger.exception("Could not queue fetch job for %s", body.url)
        context = {"activity_id": uuid4().hex, "source": "product_details"}
        log_fetch_error(f"Could not queue fetch job ({type(exc).__name__})", url=body.url, stage="final", **context)
        log_fetch_attempt(body.url, "queue_failed", **context)
        raise HTTPException(
            status_code=503,
            detail="Product fetching is temporarily unavailable. Please fill in the details manually.",
        )
    return {"job_id": task.id}


@router.get("/fetch-status/{job_id}")
async def fetch_url_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
):
    """Poll the result of a fetch_item_metadata job submitted via POST /fetch-url."""
    from celery.result import AsyncResult
    result = AsyncResult(job_id, app=_celery_app)
    if result.state in ("PENDING", "STARTED", "RETRY"):
        return {"status": "processing"}
    if result.state == "SUCCESS":
        data = result.result or {}
        if not isinstance(data, dict):
            return {"status": "error", "detail": "Could not extract product details. Try filling in the details manually."}
        if data.get("_method") == "failed":
            if data.get("_error") == "bot_protected":
                return {"status": "error", "detail": "This site uses bot protection and cannot be scraped automatically. Please fill in the details manually."}
            return {"status": "error", "detail": "Could not extract product details. Try filling in the details manually."}
        return {"status": "done", "result": data}
    return {"status": "error", "detail": "Could not extract product details. Try filling in the details manually."}


def _get_item_or_404(db: Session, item_id: int) -> Item:
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


def _get_wishlist_or_404(db: Session, wishlist_id: int) -> WishList:
    wishlist = db.query(WishList).filter(WishList.id == wishlist_id).first()
    if not wishlist:
        raise HTTPException(status_code=404, detail="Wishlist not found")
    return wishlist


def _ensure_view_access(db: Session, wishlist_id: int, user_id: int) -> tuple[WishList, bool]:
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    is_owner = wishlist.owner_id == user_id
    is_shared = db.query(SharedList).filter(
        SharedList.wishlist_id == wishlist_id,
        SharedList.user_id == user_id
    ).first() is not None

    if not (is_owner or is_shared or (wishlist.is_public and shares_group(db, wishlist.owner_id, user_id))):
        raise HTTPException(status_code=403, detail="Not authorized")

    return wishlist, is_owner


def _can_edit_items(db: Session, wishlist: WishList, user_id: int) -> bool:
    """Returns True if user can add/edit/delete items on this wishlist."""
    if wishlist.owner_id == user_id:
        return True
    share = db.query(SharedList).filter(
        SharedList.wishlist_id == wishlist.id,
        SharedList.user_id == user_id
    ).first()
    return share is not None and share.permission_level in ('editor', 'manager')


def bought_fields(item: Item, can_see_details: bool, current_user_id: int | None = None) -> dict:
    """Owner-recorded purchase info. Name and email only go to people who can edit the list."""
    marked = item.bought_marked_at is not None
    data = {"marked_bought": marked}
    if can_see_details:
        data["bought_by_me"] = bool(marked and current_user_id is not None and item.bought_by_user_id == current_user_id)
        data["bought_by_name"] = item.bought_by_name if marked else None
        data["bought_by_email"] = item.bought_by_email if marked else None
        data["bought_marked_at"] = item.bought_marked_at.isoformat() if marked else None
    return data


def _claim_totals(item: Item) -> tuple[int, int]:
    """Return (total_reserved, total_purchased) for an item."""
    total_reserved = sum(r.quantity for r in item.reservations)
    total_purchased = sum(p.quantity for p in item.purchases)
    return total_reserved, total_purchased


@router.post("/")
async def create_item(
    wishlist_id: int = Form(...),
    title: str = Form(..., max_length=255),
    description: Optional[str] = Form(None, max_length=1000),
    url: Optional[str] = Form(None, max_length=2048),
    price: Optional[str] = Form(None),
    currency: Optional[str] = Form(None, max_length=3),
    priority: int = Form(3),
    quantity: int = Form(1),
    notes: Optional[str] = Form(None, max_length=2000),
    image_url: Optional[str] = Form(None, max_length=2048),
    item_type: str = Form('regular'),
    goal_amount: Optional[float] = Form(None),
    hide_goal_progress: bool = Form(True),
    contribution_end_date: Optional[str] = Form(None),
    cap_at_goal: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new item in a wishlist."""
    from datetime import datetime, timezone as tz
    wishlist = _get_wishlist_or_404(db, wishlist_id)
    if not _can_edit_items(db, wishlist, current_user.id):
        raise HTTPException(status_code=403, detail="You don't have permission to add items to this wishlist")

    validate_safe_url(url)
    validate_safe_url(image_url)

    if quantity < 1:
        raise HTTPException(status_code=422, detail="Quantity must be at least 1")

    if item_type not in ('regular', 'money_goal', 'voucher'):
        raise HTTPException(status_code=422, detail="item_type must be 'regular', 'money_goal', or 'voucher'")

    if item_type == 'money_goal':
        if not goal_amount or goal_amount <= 0:
            raise HTTPException(status_code=422, detail="goal_amount must be a positive number for money goal items")

    sanitized_price = _sanitize_price(price) if item_type in ('regular', 'voucher') else None

    # Parse contribution end date if provided
    parsed_end_date = None
    if item_type == 'money_goal' and contribution_end_date:
        try:
            parsed_end_date = datetime.fromisoformat(contribution_end_date.replace('Z', '+00:00'))
            if parsed_end_date.tzinfo is None:
                parsed_end_date = parsed_end_date.replace(tzinfo=tz.utc)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=422, detail="Invalid contribution_end_date format")

    item = Item(
        wishlist_id=wishlist_id,
        owner_id=current_user.id,
        title=title,
        description=description,
        url=url if item_type in ('regular', 'voucher') else None,
        price=sanitized_price,
        currency=currency or current_user.preferred_currency or "USD",
        priority=priority,
        quantity=quantity,
        notes=notes,
        image_url=image_url or None,
        item_type=item_type,
        goal_amount=goal_amount if item_type == 'money_goal' else None,
        hide_goal_progress=hide_goal_progress if item_type == 'money_goal' else False,
        contribution_end_date=parsed_end_date,
        cap_at_goal=cap_at_goal if item_type == 'money_goal' else False,
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    # Trigger achievement check
    new_achievements = []
    try:
        from app.services.achievement_service import check_and_award
        new_achievements = check_and_award(db, current_user.id)
    except Exception:
        pass

    if sanitized_price:
        try:
            from app.services.achievement_service import check_price_achievements
            price_achievements = check_price_achievements(db, current_user.id, sanitized_price, currency or 'USD')
            new_achievements.extend(price_achievements)
        except Exception:
            pass

    # Seasonal/time-based achievement checks
    try:
        from app.services.achievement_service import (
            check_night_owl_achievement, check_easter_achievement, check_halloween_achievement
        )
        new_achievements.extend(check_night_owl_achievement(db, current_user.id, current_user))
        new_achievements.extend(check_easter_achievement(db, current_user.id, current_user))
        new_achievements.extend(check_halloween_achievement(db, current_user.id, current_user))
    except Exception:
        pass

    return {"message": "Item created successfully", "item_id": item.id, "new_achievements": new_achievements}


@router.get("/watched")
async def list_watched_items(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Every item the current user is watching, with price stats and a sparkline for each."""
    watches = db.query(ItemWatch).filter(ItemWatch.user_id == current_user.id).all()
    if not watches:
        return {"summary": {"watching": 0, "drops_this_week": 0, "near_lowest": 0}, "items": []}

    items = {
        i.id: i for i in db.query(Item).filter(Item.id.in_([w.item_id for w in watches])).all()
    }

    access: dict = {}

    def _access_for(wishlist_id: int):
        if wishlist_id not in access:
            try:
                access[wishlist_id] = _ensure_view_access(db, wishlist_id, current_user.id)
            except HTTPException:
                access[wishlist_id] = None
        return access[wishlist_id]

    visible = []
    for watch in watches:
        item = items.get(watch.item_id)
        if not item or item.item_type == "money_goal":
            continue
        granted = _access_for(item.wishlist_id)
        if granted:
            visible.append((watch, item, granted[0], granted[1]))

    history_by_item: dict = {}
    if visible:
        rows = (
            db.query(PriceHistory.item_id, PriceHistory.price, PriceHistory.recorded_at)
            .filter(PriceHistory.item_id.in_([item.id for _, item, _, _ in visible]))
            .order_by(PriceHistory.item_id, PriceHistory.recorded_at.asc())
            .all()
        )
        for item_id, price, recorded_at in rows:
            history_by_item.setdefault(item_id, []).append((price, recorded_at))

    results = []
    drops = 0
    near = 0
    for watch, item, wishlist, is_owner in visible:
        history = history_by_item.get(item.id, [])
        stats = summarise_history(history)
        price = item.price
        if price is None and stats["sparkline"]:
            price = stats["sparkline"][-1][0]
        is_lowest, near_lowest = lowest_flags(price, stats)
        recent_drop = is_recent_drop(stats)
        drops += recent_drop
        near += near_lowest
        owner = wishlist.owner
        results.append({
            "item_id": item.id,
            "title": item.title,
            "url": item.url,
            "image_url": item.image_url,
            "currency": item.currency or "USD",
            "price": price,
            "wishlist_id": wishlist.id,
            "wishlist_name": wishlist.name,
            "owner_name": wishlist.managed_for_name or (owner.full_name or owner.username if owner else None),
            "is_owner": is_owner,
            "last_price_check": item.last_price_check.isoformat() if item.last_price_check else None,
            "scraping_error": item.scraping_error,
            "last_recorded_at": history[-1][1].isoformat() if history else None,
            "watched_since": watch.created_at.isoformat() if watch.created_at else None,
            "target_price": watch.target_price,
            "target_reached": bool(watch.target_price and price is not None and price <= watch.target_price),
            "check_count": stats["check_count"],
            "first_price": stats["first_price"],
            "first_recorded_at": stats["first_recorded_at"].isoformat() if stats["first_recorded_at"] else None,
            "lowest_price": stats["lowest_price"],
            "lowest_at": stats["lowest_at"].isoformat() if stats["lowest_at"] else None,
            "highest_price": stats["highest_price"],
            "change_since_first_pct": stats["change_since_first_pct"],
            "last_change_pct": stats["last_change_pct"],
            "last_change_at": stats["last_change_at"].isoformat() if stats["last_change_at"] else None,
            "recent_drop": recent_drop,
            "is_lowest": is_lowest,
            "near_lowest": near_lowest,
            "sparkline": [
                {"price": p, "recorded_at": at.isoformat()} for p, at in stats["sparkline"]
            ],
        })

    return {
        "summary": {"watching": len(results), "drops_this_week": drops, "near_lowest": near},
        "items": results,
    }


@router.get("/{item_id}")
async def get_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get item details with optional currency conversion."""
    from app.core.currency import get_exchange_rates, convert_price

    item = _get_item_or_404(db, item_id)
    _wishlist, is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    is_watched = db.query(ItemWatch).filter(
        ItemWatch.item_id == item_id,
        ItemWatch.user_id == current_user.id
    ).first() is not None

    # Determine whether the owner should see contribution progress
    # (hide_goal_progress hides FROM THE OWNER; contributors always see progress)
    from datetime import datetime, timezone as tz
    contributions_total = sum(c.amount for c in item.money_contributions)
    contributions_count = len(item.money_contributions)
    end_date_passed = (
        item.contribution_end_date is not None and
        datetime.now(tz.utc) >= item.contribution_end_date
    )
    owner_can_see_progress = (not item.hide_goal_progress) or end_date_passed

    result = {
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "url": item.url,
        "image_url": item.image_url,
        "price": item.price,
        "currency": item.currency,
        "priority": item.priority,
        "quantity": item.quantity,
        "notes": item.notes,
        "is_watched": is_watched,
        "created_at": item.created_at,
        "item_type": item.item_type or 'regular',
        "goal_amount": item.goal_amount,
        "hide_goal_progress": item.hide_goal_progress if item.hide_goal_progress is not None else True,
        "contribution_end_date": item.contribution_end_date.isoformat() if item.contribution_end_date else None,
        "cap_at_goal": item.cap_at_goal if item.cap_at_goal is not None else False,
        # Owner sees progress only if opted-in or end date passed; contributors always see it
        "contributions_total": contributions_total if (not is_owner or owner_can_see_progress) else None,
        "contributions_count": contributions_count if (not is_owner or owner_can_see_progress) else None,
        "my_contribution_amount": sum(c.amount for c in item.money_contributions if c.user_id == current_user.id) if not is_owner else None,
    }

    result.update(bought_fields(item, _can_edit_items(db, _wishlist, current_user.id), current_user.id))

    if is_owner:
        # Owner sees no claim/contribution details — gifts should be a surprise
        result["is_purchased"] = False
    else:
        # Non-owners see claim status
        total_reserved, total_purchased = _claim_totals(item)
        quantity_available = max(0, item.quantity - total_reserved - total_purchased)
        my_reservation = next((r for r in item.reservations if r.user_id == current_user.id), None)
        my_purchase = next((p for p in item.purchases if p.buyer_id == current_user.id), None)

        result["is_purchased"] = item.is_purchased
        result["quantity_reserved"] = total_reserved
        result["quantity_purchased"] = total_purchased
        result["quantity_available"] = quantity_available
        result["my_reservation_quantity"] = my_reservation.quantity if my_reservation else 0
        result["my_reservation_expires_at"] = _iso(my_reservation.expires_at) if my_reservation else None
        result["my_purchase_quantity"] = my_purchase.quantity if my_purchase else 0

        if item.item_type == 'voucher':
            # Vouchers are never locked - anyone can buy one at any time.
            # Show a purchase history (dates + quantities) instead of a lock state.
            result["is_fully_claimed"] = False
            result["purchase_history"] = [
                {"purchased_at": p.purchased_at.isoformat() if p.purchased_at else None, "quantity": p.quantity}
                for p in sorted(item.purchases, key=lambda p: p.purchased_at or 0, reverse=True)
            ]
            result["purchase_count"] = len(item.purchases)
        else:
            result["is_fully_claimed"] = quantity_available <= 0 or item.bought_marked_at is not None

    # Apply currency conversion if user has a preference and it differs from item currency
    preferred = current_user.preferred_currency
    item_currency = (item.currency or "USD").upper()
    if (
        item.price
        and preferred
        and preferred.upper() != item_currency
    ):
        try:
            rates = await get_exchange_rates(item_currency)
            if rates:
                converted = convert_price(item.price, item_currency, preferred, rates)
                if converted is not None:
                    result["converted_price"] = converted
                    result["display_currency"] = preferred.upper()
        except Exception:
            pass  # Graceful fallback: return original price only

    return result


@router.get("/{item_id}/check-price")
async def check_item_price(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Re-fetch the item URL and return whether price data is still available."""
    item = _get_item_or_404(db, item_id)
    _wishlist, _is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    if not item.url:
        return {"has_price": False, "reason": "no_url", "current_price": None}

    if not _is_safe_url(item.url):
        return {"has_price": False, "reason": "unsafe_url", "current_price": None}

    try:
        metadata = await _fetch_url_metadata(item.url)
        new_price = metadata.get("price")
        return {
            "has_price": new_price is not None,
            "current_price": new_price,
            "currency": metadata.get("currency"),
            "reason": None if new_price else "not_found",
        }
    except Exception:
        return {"has_price": False, "reason": "fetch_error", "current_price": None}


@router.put("/{item_id}")
async def update_item(
    item_id: int,
    title: Optional[str] = Form(None, max_length=255),
    description: Optional[str] = Form(None, max_length=1000),
    url: Optional[str] = Form(None, max_length=2048),
    price: Optional[str] = Form(None),
    currency: Optional[str] = Form(None, max_length=3),
    priority: Optional[int] = Form(None),
    quantity: Optional[int] = Form(None),
    notes: Optional[str] = Form(None, max_length=2000),
    image_url: Optional[str] = Form(None, max_length=2048),
    item_type: Optional[str] = Form(None),
    goal_amount: Optional[float] = Form(None),
    hide_goal_progress: Optional[bool] = Form(None),
    contribution_end_date: Optional[str] = Form(None),
    cap_at_goal: Optional[bool] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update an item."""
    from datetime import datetime, timezone as tz
    item = _get_item_or_404(db, item_id)
    wishlist = _get_wishlist_or_404(db, item.wishlist_id)
    if not _can_edit_items(db, wishlist, current_user.id):
        raise HTTPException(status_code=403, detail="You don't have permission to update items on this wishlist")

    if title is not None:
        item.title = title
    if description is not None:
        item.description = description
    if url is not None:
        validate_safe_url(url)
        if url != item.url:
            reset_price_health(item)
        item.url = url
    if price is not None:
        item.price = _sanitize_price(price)
    if currency is not None:
        item.currency = currency
    if priority is not None:
        item.priority = priority
    if quantity is not None:
        if quantity < 1:
            raise HTTPException(status_code=422, detail="Quantity must be at least 1")
        item.quantity = quantity
    if notes is not None:
        item.notes = notes
    if image_url is not None:
        validate_safe_url(image_url)
        item.image_url = image_url or None
    if item_type is not None:
        if item_type not in ('regular', 'money_goal', 'voucher'):
            raise HTTPException(status_code=422, detail="item_type must be 'regular', 'money_goal', or 'voucher'")
        item.item_type = item_type
    if goal_amount is not None:
        if goal_amount <= 0:
            raise HTTPException(status_code=422, detail="goal_amount must be positive")
        item.goal_amount = goal_amount
    if hide_goal_progress is not None:
        item.hide_goal_progress = hide_goal_progress
    if contribution_end_date is not None:
        if contribution_end_date == '' or contribution_end_date == 'null':
            item.contribution_end_date = None
        else:
            try:
                parsed = datetime.fromisoformat(contribution_end_date.replace('Z', '+00:00'))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=tz.utc)
                item.contribution_end_date = parsed
            except (ValueError, AttributeError):
                raise HTTPException(status_code=422, detail="Invalid contribution_end_date format")
    if cap_at_goal is not None:
        item.cap_at_goal = cap_at_goal

    db.commit()
    db.refresh(item)

    return {"message": "Item updated successfully"}


@router.delete("/{item_id}")
async def delete_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete an item."""
    item = _get_item_or_404(db, item_id)
    wishlist = _get_wishlist_or_404(db, item.wishlist_id)
    if not _can_edit_items(db, wishlist, current_user.id):
        raise HTTPException(status_code=403, detail="You don't have permission to delete items on this wishlist")

    db.delete(item)
    db.commit()

    return {"message": "Item deleted successfully"}


@router.post("/{item_id}/reserve")
async def reserve_item(
    item_id: int,
    quantity: int = Form(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Reserve an item (I plan to buy this). Prevents duplicates by showing others it's claimed."""
    item = _get_item_or_404(db, item_id)
    _wishlist, is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    if is_owner:
        raise HTTPException(status_code=400, detail="You cannot reserve your own item")
    if item.item_type == 'voucher':
        raise HTTPException(status_code=400, detail="Vouchers can be bought directly at any time and don't need to be reserved")
    if item.bought_marked_at is not None:
        raise HTTPException(status_code=400, detail="This item has already been marked as bought")
    if quantity < 1:
        raise HTTPException(status_code=422, detail="Quantity must be at least 1")
    if quantity > item.quantity:
        raise HTTPException(status_code=422, detail=f"Cannot reserve more than the requested quantity ({item.quantity})")

    total_reserved, total_purchased = _claim_totals(item)
    existing_reservation = next((r for r in item.reservations if r.user_id == current_user.id), None)
    existing_qty = existing_reservation.quantity if existing_reservation else 0

    # How much capacity is left (excluding caller's current reservation)
    capacity = item.quantity - (total_reserved - existing_qty) - total_purchased
    if quantity > capacity:
        raise HTTPException(
            status_code=422,
            detail=f"Only {capacity} unit(s) available to reserve"
        )

    if existing_reservation:
        existing_reservation.quantity = quantity
    else:
        reservation = ItemReservation(
            item_id=item_id,
            user_id=current_user.id,
            quantity=quantity,
            expires_at=new_expiry(),
        )
        db.add(reservation)

    db.commit()
    db.refresh(item)
    total_reserved, total_purchased = _claim_totals(item)
    my_reservation = next((r for r in item.reservations if r.user_id == current_user.id), None)
    return {
        "message": "Item reserved",
        "reservation_days": RESERVATION_DAYS,
        "expires_at": _iso(my_reservation.expires_at) if my_reservation else None,
        "quantity_reserved": total_reserved,
        "quantity_purchased": total_purchased,
        "quantity_available": max(0, item.quantity - total_reserved - total_purchased),
    }


@router.delete("/{item_id}/reserve")
async def unreserve_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a reservation for an item."""
    item = _get_item_or_404(db, item_id)
    _ensure_view_access(db, item.wishlist_id, current_user.id)

    reservation = db.query(ItemReservation).filter(
        ItemReservation.item_id == item_id,
        ItemReservation.user_id == current_user.id
    ).first()

    if not reservation:
        raise HTTPException(status_code=404, detail="No reservation found for this item")

    db.delete(reservation)
    db.commit()
    return {"message": "Reservation removed"}


@router.post("/{item_id}/purchase")
async def mark_as_purchased(
    item_id: int,
    quantity: int = Form(1),
    purchase_price: Optional[float] = Form(None),
    notes: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark an item as purchased."""
    item = _get_item_or_404(db, item_id)
    _wishlist, is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    if is_owner:
        raise HTTPException(status_code=400, detail="Cannot purchase your own item")
    if item.bought_marked_at is not None:
        raise HTTPException(status_code=400, detail="This item has already been marked as bought")
    if quantity < 1:
        raise HTTPException(status_code=422, detail="Quantity must be at least 1")

    my_reservation = next((r for r in item.reservations if r.user_id == current_user.id), None)

    if item.item_type == 'voucher':
        # Vouchers are never locked - any number of people can buy one at any
        # time, so there's no capacity check and no "already purchased" limit.
        pass
    else:
        # Check if caller already has a purchase record
        existing_purchase = next((p for p in item.purchases if p.buyer_id == current_user.id), None)
        if existing_purchase:
            raise HTTPException(status_code=400, detail="You have already purchased this item")

        # Validate capacity (reservations by others + existing purchases)
        total_reserved, total_purchased = _claim_totals(item)
        # Exclude caller's own reservation from capacity check (purchasing replaces reservation)
        reserved_by_others = total_reserved - (my_reservation.quantity if my_reservation else 0)
        capacity = item.quantity - reserved_by_others - total_purchased
        if quantity > capacity:
            raise HTTPException(
                status_code=422,
                detail=f"Only {capacity} unit(s) available to purchase"
            )

    # Remove caller's reservation if it exists (purchasing supersedes reservation)
    if my_reservation:
        db.delete(my_reservation)

    purchase = Purchase(
        item_id=item_id,
        buyer_id=current_user.id,
        quantity=quantity,
        purchase_price=purchase_price or item.price,
        notes=notes,
    )
    db.add(purchase)

    # If fully purchased, mark item as purchased (vouchers are never "fully" purchased)
    if item.item_type != 'voucher':
        _, total_purchased = _claim_totals(item)
        total_after = total_purchased + quantity
        if total_after >= item.quantity:
            item.is_purchased = True

    db.commit()

    # Achievement checks for the buyer
    new_achievements = []
    try:
        from app.services.achievement_service import check_holiday_spirit_achievement
        new_achievements.extend(check_holiday_spirit_achievement(db, current_user.id, current_user))
    except Exception:
        pass

    return {"message": "Item marked as purchased", "new_achievements": new_achievements}


@router.delete("/{item_id}/purchase")
async def unmark_as_purchased(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Unmark an item as purchased."""
    item = _get_item_or_404(db, item_id)
    _ensure_view_access(db, item.wishlist_id, current_user.id)

    # Vouchers may have several purchase records for the same buyer; undo the most recent one.
    purchase = db.query(Purchase).filter(
        Purchase.item_id == item_id,
        Purchase.buyer_id == current_user.id
    ).order_by(Purchase.purchased_at.desc()).first()

    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")

    if item.item_type != 'voucher':
        item.is_purchased = False
    db.delete(purchase)
    db.commit()

    return {"message": "Purchase removed"}


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/{item_id}/mark-bought")
async def mark_item_bought(
    item_id: int,
    bought_by_name: Optional[str] = Form(None, max_length=100),
    bought_by_email: Optional[str] = Form(None, max_length=254),
    bought_by_self: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Record that an item was bought and by whom. List owner and co-owners only."""
    from datetime import datetime, timezone as tz
    item = _get_item_or_404(db, item_id)
    wishlist = _get_wishlist_or_404(db, item.wishlist_id)
    if not _can_edit_items(db, wishlist, current_user.id):
        raise HTTPException(status_code=403, detail="You don't have permission to mark items as bought on this wishlist")
    if item.item_type == 'voucher':
        raise HTTPException(status_code=400, detail="Vouchers stay open for anyone to buy and can't be marked as bought")

    if bought_by_self:
        name = (current_user.full_name or current_user.username or "").strip()
        email = (current_user.email or "").strip() or None
        item.bought_by_user_id = current_user.id
    else:
        name = (bought_by_name or "").strip()
        if not name:
            raise HTTPException(status_code=422, detail="Please enter the name of the person who bought it")
        email = (bought_by_email or "").strip() or None
        if email and not _EMAIL_RE.match(email):
            raise HTTPException(status_code=422, detail="That email address doesn't look right")
        item.bought_by_user_id = None

    item.bought_by_name = name
    item.bought_by_email = email
    item.bought_marked_at = datetime.now(tz.utc)
    item.is_purchased = True
    db.commit()
    db.refresh(item)

    new_achievements = []
    if bought_by_self:
        try:
            from app.services.achievement_service import check_self_gifting_achievement
            new_achievements = check_self_gifting_achievement(db, current_user.id)
        except Exception:
            pass

    return {
        "message": "Item marked as bought",
        "new_achievements": new_achievements,
        **bought_fields(item, True, current_user.id),
    }


@router.delete("/{item_id}/mark-bought")
async def unmark_item_bought(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Clear a recorded purchase. List owner and co-owners only."""
    item = _get_item_or_404(db, item_id)
    wishlist = _get_wishlist_or_404(db, item.wishlist_id)
    if not _can_edit_items(db, wishlist, current_user.id):
        raise HTTPException(status_code=403, detail="You don't have permission to change this item")
    if item.bought_marked_at is None:
        raise HTTPException(status_code=404, detail="This item isn't marked as bought")

    item.bought_by_name = None
    item.bought_by_email = None
    item.bought_marked_at = None
    item.bought_by_user_id = None

    _, total_purchased = _claim_totals(item)
    total_purchased += sum(c.quantity for c in item.guest_claims if c.claim_type == "purchase")
    item.is_purchased = total_purchased >= item.quantity
    db.commit()
    db.refresh(item)

    return {"message": "Item is no longer marked as bought", **bought_fields(item, True, current_user.id)}


@router.post("/{item_id}/contribute")
async def contribute_to_item(
    item_id: int,
    amount: float = Form(...),
    message: Optional[str] = Form(None, max_length=200),
    is_anonymous: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Contribute an amount toward a money goal item."""
    from datetime import datetime, timezone as tz
    item = _get_item_or_404(db, item_id)
    _, is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    if (item.item_type or 'regular') != 'money_goal':
        raise HTTPException(status_code=400, detail="Item is not a money goal")
    if is_owner:
        raise HTTPException(status_code=400, detail="Cannot contribute to your own item")
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be positive")
    if item.bought_marked_at is not None:
        raise HTTPException(status_code=400, detail="This item has already been marked as bought")

    # Block if contribution end date has passed
    if item.contribution_end_date and datetime.now(tz.utc) >= item.contribution_end_date:
        raise HTTPException(status_code=400, detail="Contributions for this item have closed.")

    # Block if cap_at_goal is enabled and goal is met or would be exceeded
    if item.cap_at_goal and item.goal_amount:
        current_total = sum(c.amount for c in item.money_contributions)
        if current_total >= item.goal_amount:
            raise HTTPException(status_code=400, detail="This goal has already been fully funded.")
        if current_total + amount > item.goal_amount:
            remaining = item.goal_amount - current_total
            raise HTTPException(status_code=400, detail=f"Maximum contribution is {remaining:.2f} (would exceed goal).")

    contribution = MoneyContribution(
        item_id=item_id,
        user_id=current_user.id,
        amount=amount,
        message=message,
        is_anonymous=is_anonymous,
    )
    db.add(contribution)
    db.commit()
    db.refresh(item)

    contributions_total = sum(c.amount for c in item.money_contributions)
    return {
        "message": "Contribution added",
        "contribution_id": contribution.id,
        "contributions_total": contributions_total,
        "contributions_count": len(item.money_contributions),
    }


@router.delete("/{item_id}/contributions/{contribution_id}")
async def remove_contribution(
    item_id: int,
    contribution_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a contribution. Owner can remove any; contributor can remove their own."""
    item = _get_item_or_404(db, item_id)
    _, is_owner = _ensure_view_access(db, item.wishlist_id, current_user.id)

    contribution = db.query(MoneyContribution).filter(
        MoneyContribution.id == contribution_id,
        MoneyContribution.item_id == item_id,
    ).first()
    if not contribution:
        raise HTTPException(status_code=404, detail="Contribution not found")

    if not is_owner and contribution.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorised to remove this contribution")

    db.delete(contribution)
    db.commit()
    db.refresh(item)

    contributions_total = sum(c.amount for c in item.money_contributions)
    return {
        "message": "Contribution removed",
        "contributions_total": contributions_total,
        "contributions_count": len(item.money_contributions),
    }


@router.post("/{item_id}/watch")
async def watch_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Watch an item for price drop notifications."""
    item = _get_item_or_404(db, item_id)
    _ensure_view_access(db, item.wishlist_id, current_user.id)

    if not item.url:
        raise HTTPException(status_code=400, detail="Item has no URL to monitor for price changes")

    existing = db.query(ItemWatch).filter(
        ItemWatch.item_id == item_id,
        ItemWatch.user_id == current_user.id
    ).first()
    if existing:
        return {"message": "Already watching this item"}

    watch = ItemWatch(item_id=item_id, user_id=current_user.id)
    db.add(watch)
    db.commit()
    return {"message": "Now watching this item for price drops"}


class WatchTargetUpdate(BaseModel):
    target_price: Optional[float] = Field(default=None, gt=0, lt=1_000_000_000)


@router.patch("/{item_id}/watch")
async def update_watch_target(
    item_id: int,
    body: WatchTargetUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Set or clear the price at which the current user wants to be alerted."""
    watch = db.query(ItemWatch).filter(
        ItemWatch.item_id == item_id,
        ItemWatch.user_id == current_user.id
    ).first()
    if not watch:
        raise HTTPException(status_code=404, detail="Not watching this item")
    watch.target_price = body.target_price
    db.commit()
    return {"message": "Target price updated", "target_price": watch.target_price}


@router.delete("/{item_id}/watch")
async def unwatch_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Stop watching an item for price drop notifications."""
    watch = db.query(ItemWatch).filter(
        ItemWatch.item_id == item_id,
        ItemWatch.user_id == current_user.id
    ).first()
    if not watch:
        raise HTTPException(status_code=404, detail="Not watching this item")
    db.delete(watch)
    db.commit()
    return {"message": "Stopped watching this item"}


@router.get("/{item_id}/price-history")
async def get_price_history(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return the recorded price history for an item, oldest-first."""
    item = _get_item_or_404(db, item_id)
    _ensure_view_access(db, item.wishlist_id, current_user.id)

    history = (
        db.query(PriceHistory)
        .filter(PriceHistory.item_id == item_id)
        .order_by(PriceHistory.recorded_at.asc())
        .all()
    )
    return {
        "currency": item.currency or "USD",
        "history": [
            {"price": h.price, "recorded_at": h.recorded_at.isoformat()}
            for h in history
        ],
    }
