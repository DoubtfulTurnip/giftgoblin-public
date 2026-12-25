"""Content for the "your reservation ends tomorrow" email. The worker wraps the HTML in the branded shell and sends it."""
import html
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


@dataclass
class ExpiringReservation:
    item_title: str
    wishlist_name: str
    owner_name: str
    wishlist_id: int
    expires_at: datetime


def _local(value: datetime, tz_name: str | None) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    try:
        return value.astimezone(ZoneInfo(tz_name)) if tz_name else value.astimezone(timezone.utc)
    except Exception:
        return value.astimezone(timezone.utc)


def format_when(value: datetime, tz_name: str | None = None) -> str:
    local = _local(value, tz_name)
    hour = local.strftime("%I").lstrip("0") or "12"
    zone = local.strftime("%Z") or "UTC"
    return f"{local.strftime('%A')} {local.day} {local.strftime('%B')} at {hour}:{local.strftime('%M')} {local.strftime('%p').lower()} {zone}"


def build_expiry_email(
    user_name: str,
    reservations: list[ExpiringReservation],
    frontend_url: str = "",
    tz_name: str | None = None,
) -> tuple[str, str, str]:
    """Returns (subject, plain text, inner HTML)."""
    count = len(reservations)
    base = frontend_url.rstrip("/")
    many = count != 1

    if many:
        subject = f"{count} of your reserved gifts become available again tomorrow"
    else:
        subject = f"Your reservation for {reservations[0].item_title} ends tomorrow"

    intro = (
        "These reservations end within the next 24 hours. "
        if many else "This reservation ends within the next 24 hours. "
    ) + "If you haven't bought the gift by then, it will be marked as available again and anyone on the list will be able to buy it."

    text_lines = [
        f"- {r.item_title} ({r.owner_name}'s \"{r.wishlist_name}\"), ends {format_when(r.expires_at, tz_name)}"
        + (f"\n  {base}/wishlists/{r.wishlist_id}" if base else "")
        for r in reservations
    ]
    text = (
        f"Hi {user_name},\n\n{intro}\n\n"
        + "\n".join(text_lines)
        + "\n\nAlready bought it? Open the list and mark it as purchased so nobody else buys it too.\n\n"
        "You can turn these reminders off in your notification settings.\n\n"
        "Happy gifting!\n- GiftGoblin"
    )

    rows = []
    for r in reservations:
        title = html.escape(r.item_title)
        if base:
            title = (
                f'<a href="{html.escape(base)}/wishlists/{r.wishlist_id}" '
                f'style="color:#15803d;text-decoration:none;font-weight:600">{title}</a>'
            )
        else:
            title = f"<strong>{title}</strong>"
        rows.append(
            "<tr>"
            f'<td style="padding:12px 16px;font-size:15px;color:#374151;border-bottom:1px solid #f3f4f6">{title}<br>'
            f'<span style="font-size:13px;color:#6b7280">{html.escape(r.owner_name)}&#8217;s &#8220;{html.escape(r.wishlist_name)}&#8221;</span></td>'
            f'<td style="padding:12px 16px;font-size:14px;color:#b45309;border-bottom:1px solid #f3f4f6;white-space:nowrap;text-align:right">'
            f"Ends {html.escape(format_when(r.expires_at, tz_name))}</td>"
            "</tr>"
        )

    cta = ""
    if base:
        target = f"{base}/wishlists/{reservations[0].wishlist_id}" if not many else base
        label = "Mark it as bought" if not many else "Open GiftGoblin"
        cta = (
            '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:24px"><tr><td align="center">'
            f'<a href="{html.escape(target)}" style="display:inline-block;background:#16a34a;color:#ffffff;'
            f'text-decoration:none;padding:13px 32px;border-radius:8px;font-weight:600;font-size:15px">{label} &#8594;</a>'
            "</td></tr></table>"
        )

    content = f"""
<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">&#9203; {'Reservations end tomorrow' if many else 'Reservation ends tomorrow'}</h2>
<p style="margin:0 0 24px;font-size:15px;color:#6b7280">Buy it soon, or it goes back on the shelf.</p>
<p style="margin:0 0 16px;font-size:15px;color:#374151">Hi <strong>{html.escape(user_name)}</strong>,</p>
<p style="margin:0 0 20px;font-size:15px;color:#374151">{html.escape(intro)}</p>
<table width="100%" cellpadding="0" cellspacing="0" border="0"
       style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:10px;margin:0 0 20px">
  <tr><td>
    <table width="100%" cellpadding="0" cellspacing="0" border="0">
      {''.join(rows)}
    </table>
  </td></tr>
</table>
<p style="margin:0 0 8px;font-size:15px;color:#374151">Already bought it? Open the list and mark it as purchased so nobody else buys it too.</p>
{cta}
<p style="margin:24px 0 0;font-size:12px;color:#9ca3af;text-align:center">You can turn these reminders off in your notification settings.</p>"""
    return subject, text, content
