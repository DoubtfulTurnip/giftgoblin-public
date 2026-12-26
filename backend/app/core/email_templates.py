import html
from typing import NamedTuple, Optional, Sequence

GREEN = "#16a34a"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


class Safe(str):
    """A fragment of HTML that has already been escaped or built by this module."""


class Email(NamedTuple):
    subject: str
    text: str
    html: str


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _part(value) -> str:
    return str(value) if isinstance(value, Safe) else esc(value)


def frag(*parts) -> Safe:
    return Safe("".join(_part(p) for p in parts))


def b(text) -> Safe:
    return Safe(f"<strong>{esc(text)}</strong>")


def em(text) -> Safe:
    return Safe(f"<em>{esc(text)}</em>")


def link(label, url) -> Safe:
    if not url:
        return Safe(esc(label))
    return Safe(f'<a href="{esc(url)}" style="color:{GREEN};text-decoration:underline">{esc(label)}</a>')


def url_for(base: str, path: str = "") -> str:
    base = (base or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}{path}"


def wishlist_url(base: str, wishlist_id: int) -> str:
    return url_for(base, f"/wishlists/{int(wishlist_id)}")


def item_url(base: str, wishlist_id: int, item_id: int) -> str:
    return url_for(base, f"/wishlists/{int(wishlist_id)}?item={int(item_id)}")


def heading(title: str, subtitle: Optional[str] = None, icon: str = "") -> Safe:
    prefix = f"{icon} " if icon else ""
    out = f'<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">{prefix}{esc(title)}</h2>'
    if subtitle:
        out += f'<p style="margin:0 0 24px;font-size:15px;color:#6b7280">{esc(subtitle)}</p>'
    else:
        out += '<div style="margin:0 0 18px"></div>'
    return Safe(out)


def p(*parts, muted: bool = False, small: bool = False) -> Safe:
    colour = "#6b7280" if muted else "#374151"
    size = "13px" if small else "15px"
    return Safe(f'<p style="margin:0 0 16px;font-size:{size};color:{colour};line-height:1.5">{frag(*parts)}</p>')


def button(label: str, url: str, secondary: bool = False) -> Safe:
    if not url:
        return Safe("")
    if secondary:
        style = (
            f"display:inline-block;background:#ffffff;color:{GREEN};text-decoration:none;"
            f"padding:11px 28px;border-radius:8px;font-weight:600;font-size:15px;border:2px solid {GREEN}"
        )
    else:
        style = (
            f"display:inline-block;background:{GREEN};color:#ffffff;text-decoration:none;"
            "padding:13px 32px;border-radius:8px;font-weight:600;font-size:15px"
        )
    return Safe(
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:20px">'
        f'<tr><td align="center"><a href="{esc(url)}" style="{style}">{esc(label)} &#8594;</a></td></tr></table>'
    )


def buttons(*specs) -> Safe:
    out = []
    for i, (label, url) in enumerate(specs):
        out.append(button(label, url, secondary=i > 0))
    return Safe("".join(out))


def box(*inner, padding: str = "16px 20px") -> Safe:
    return Safe(
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:10px;margin:0 0 8px">'
        f'<tr><td style="padding:{padding}">{"".join(_part(i) for i in inner)}</td></tr></table>'
    )


def list_rows(rows: Sequence) -> Safe:
    body = "".join(
        f'<tr><td style="padding:9px 0;border-bottom:1px solid #f3f4f6;font-size:15px;color:#374151;line-height:1.5">'
        f"{_part(r)}</td></tr>"
        for r in rows
    )
    return Safe(f'<table width="100%" cellpadding="0" cellspacing="0" border="0">{body}</table>')


def wrap(content: str, base_url: str = "", footer_note: Optional[str] = None) -> str:
    home = url_for(base_url)
    brand = "&#127873; GiftGoblin"
    if home:
        brand = f'<a href="{esc(home)}" style="color:#ffffff;text-decoration:none">{brand}</a>'
    note = f"<br>{esc(footer_note)}" if footer_note else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
</head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:{FONT}">
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f3f4f6">
  <tr><td align="center" style="padding:32px 16px">
    <table width="600" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;width:100%">
      <tr>
        <td style="background:{GREEN};border-radius:12px 12px 0 0;padding:20px 32px">
          <span style="color:#ffffff;font-size:20px;font-weight:700;letter-spacing:-0.3px">{brand}</span>
        </td>
      </tr>
      <tr>
        <td style="background:#ffffff;padding:32px;border-radius:0 0 12px 12px">
          {content}
          <table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:32px">
            <tr><td style="border-top:1px solid #e5e7eb;padding-top:20px;text-align:center;font-size:12px;color:#9ca3af">
              Happy gifting! &#8212; The GiftGoblin team{note}
            </td></tr>
          </table>
        </td>
      </tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""


def _text(*blocks) -> str:
    return "\n\n".join(b for b in blocks if b) + "\n"


def _plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


class BrokenLink(NamedTuple):
    title: str
    reason: str = "page_missing"
    item_id: Optional[int] = None
    wishlist_id: Optional[int] = None


_BROKEN_REASONS = {
    "page_missing": "We haven't been able to fetch the details for this item automatically.",
    "site_gone": "This website doesn't seem to exist any more, so the details can't be fetched.",
}


def _broken_reason(reason: str) -> str:
    return _BROKEN_REASONS.get(reason, _BROKEN_REASONS["page_missing"])


def broken_links_email(name: str, links: Sequence, wishlist_id: Optional[int], base_url: str) -> Email:
    entries = [e if isinstance(e, BrokenLink) else BrokenLink(str(e)) for e in links]
    if wishlist_id is not None:
        target = wishlist_url(base_url, wishlist_id)
        label = "Open My Wishlist"
    else:
        target = url_for(base_url, "/wishlists")
        label = "Open My Wishlists"
    many = len(entries) != 1
    intro = (
        "We couldn't automatically get the details (price, picture and description) for these items on your wishlist:"
        if many else
        "We couldn't automatically get the details (price, picture and description) for this item on your wishlist:"
    )
    steps = [
        "Wait a little. We keep trying, and many of these sort themselves out over time.",
        "Or open the item in GiftGoblin, choose Edit and enter the details yourself. "
        "Once an item has details, we won't email you about it again.",
    ]
    why = "Nothing is broken on your side. Some shops simply don't let us read their pages."

    def item_link_for(e: BrokenLink) -> str:
        wid = e.wishlist_id if e.wishlist_id is not None else wishlist_id
        return item_url(base_url, wid, e.item_id) if wid is not None and e.item_id is not None else ""

    text_items = []
    for e in entries:
        item_link = item_link_for(e)
        text_items.append(f"  • {e.title}\n    {_broken_reason(e.reason)}" + (f"\n    {item_link}" if item_link else ""))
    text = _text(
        f"Hi {name},",
        intro,
        "\n\n".join(text_items),
        why,
        "What you can do:\n" + "\n".join(f"  {i}. {s}" for i, s in enumerate(steps, 1)),
        f"Open your wishlist: {target}" if target else "Log in to GiftGoblin to add the details.",
        "— GiftGoblin",
    )
    rows = []
    for e in entries:
        rows.append(frag(
            Safe('<span style="font-weight:600;color:#111827">'),
            link(e.title, item_link_for(e)),
            Safe('</span><br><span style="font-size:14px;color:#6b7280">'),
            _broken_reason(e.reason),
            Safe("</span>"),
        ))
    content = frag(
        heading(
            "We couldn't fetch some of your items" if many else "We couldn't fetch one of your items",
            "We check your wishlist links once a month to see whether the details can be read automatically.",
            "&#128279;",
        ),
        p("Hi ", b(name), ","),
        p(intro),
        box(list_rows(rows), padding="4px 20px"),
        p(why, muted=True, small=True),
        p(b("What you can do")),
        Safe(
            '<ol style="margin:0 0 16px;padding-left:20px;font-size:15px;color:#374151;line-height:1.6">'
            + "".join(f"<li>{esc(s)}</li>" for s in steps)
            + "</ol>"
        ),
        button(label, target),
    )
    return Email("GiftGoblin: We couldn't fetch details for some of your wishlist items", text, wrap(content, base_url))


def price_watch_warning_email(name: str, title: str, reason: str, detail: str, failures: int,
                              checks_left: int, wishlist_id: int, item_id: int, base_url: str) -> Email:
    target = item_url(base_url, wishlist_id, item_id)
    text = _text(
        f"Hi {name},",
        f"GiftGoblin could not check the price of \"{title}\" on your price watch. "
        f"The last {_plural(failures, 'check')} in a row failed.",
        f"Likely reason: {reason}. {detail}",
        f"If it keeps failing, price watching for this item will be paused after {_plural(checks_left, 'more failed check')} "
        "and we will let you know.",
        f"View the item: {target}" if target else "Log in to GiftGoblin to view the item.",
        "GiftGoblin",
    )
    content = frag(
        heading("Price checks are failing", f"We are having trouble checking the price of {title}.", icon="&#9888;&#65039;"),
        p("Hi ", b(name), ","),
        p("The last ", b(_plural(failures, "price check")), " for ", b(title), " in a row failed."),
        box(p(b(reason)), p(detail, muted=True, small=True)),
        p("If it keeps failing, price watching for this item will be paused after ",
          b(_plural(checks_left, "more failed check")), ". We will let you know if that happens."),
        button("View item", target),
    )
    return Email(f"GiftGoblin: Price checks are failing for {title}", text, wrap(content, base_url))


def price_watch_paused_email(name: str, title: str, reason: str, detail: str, failures: int,
                             wishlist_id: int, item_id: int, base_url: str) -> Email:
    target = item_url(base_url, wishlist_id, item_id)
    text = _text(
        f"Hi {name},",
        f"Price watching for \"{title}\" has been paused after {_plural(failures, 'failed check')} in a row.",
        f"Likely reason: {reason}. {detail}",
        "Your watch is still saved, but you will not get price drop alerts for this item until checking is switched back on. "
        "It restarts automatically when the item's link is updated, or an admin can switch it back on.",
        f"View the item: {target}" if target else "Log in to GiftGoblin to view the item.",
        "GiftGoblin",
    )
    content = frag(
        heading("Price watching paused", f"We have stopped checking the price of {title}.", icon="&#9208;&#65039;"),
        p("Hi ", b(name), ","),
        p("Price watching for ", b(title), " has been paused after ", b(_plural(failures, "failed check")), " in a row."),
        box(p(b(reason)), p(detail, muted=True, small=True)),
        p("Your watch is still saved, but you will not get price drop alerts for this item until checking is switched "
          "back on. It restarts automatically when the item's link is updated, or an admin can switch it back on."),
        button("View item", target),
    )
    return Email(f"GiftGoblin: Price watching paused for {title}", text, wrap(content, base_url))


def price_watch_paused_admin_email(name: str, title: str, reason: str, detail: str, failures: int, watchers: int,
                                   wishlist_id: int, item_id: int, base_url: str) -> Email:
    admin_url = url_for(base_url, "/admin")
    target = item_url(base_url, wishlist_id, item_id)
    text = _text(
        f"Hi {name},",
        f"Price watching was paused for \"{title}\" after {_plural(failures, 'failed check')} in a row. "
        f"Everyone watching it ({watchers}) will get a grouped update.",
        f"Likely reason: {reason}. {detail}",
        f"Switch it back on in the Admin panel under Price watching: {admin_url}" if admin_url
        else "Switch it back on in the Admin panel under Price watching.",
        "GiftGoblin",
    )
    content = frag(
        heading("Price watching paused", f"An item stopped being checked: {title}.", icon="&#9208;&#65039;"),
        p("Hi ", b(name), ","),
        p("Price watching was paused for ", b(title), " after ", b(_plural(failures, "failed check")), " in a row. ",
          f"Everyone watching it ({watchers}) will get a grouped update."),
        box(p(b(reason)), p(detail, muted=True, small=True)),
        p("You can see every paused item and switch them back on in the Admin panel under Price watching."),
        buttons(("Open Admin Panel", admin_url), ("View item", target)),
    )
    return Email(f"GiftGoblin: Price watching paused for {title}", text, wrap(content, base_url))


def tier_unavailable_admin_email(name: str, tier_label: str, reason: str, resumes_in: str, base_url: str) -> Email:
    admin_url = url_for(base_url, "/admin")
    text = _text(
        f"Hi {name},",
        f"{tier_label} stopped accepting requests, so GiftGoblin has paused it.",
        reason,
        f"It will be tried again {resumes_in}. While it is paused, shops that only {tier_label} can read "
        "will fail to load. Price watches stay active, and shoppers do not receive an outage email.",
        "If this is a free plan, check the usage on your account, or set a monthly fetch limit in the Admin panel "
        "so GiftGoblin stops before the plan runs out.",
        f"Admin panel: {admin_url}" if admin_url else "Open the Admin panel to check.",
        "GiftGoblin",
    )
    content = frag(
        heading(f"{tier_label} paused", "A page-reading service stopped accepting requests.", icon="&#9888;&#65039;"),
        p("Hi ", b(name), ","),
        p(b(tier_label), " stopped accepting requests, so GiftGoblin has paused it."),
        box(p(b(reason)), p(f"It will be tried again {resumes_in}.", muted=True, small=True)),
        p("While it is paused, shops that only ", tier_label, " can read will fail to load. "
          "Price watches stay active, and shoppers do not receive an outage email."),
        p("On a free plan, check the usage on your account, or set a monthly fetch limit in the Admin panel so "
          "GiftGoblin stops before the plan runs out."),
        buttons(("Open Admin Panel", admin_url)),
    )
    return Email(f"GiftGoblin: {tier_label} has been paused", text, wrap(content, base_url))


def tier_recovered_admin_email(name: str, tier_label: str, base_url: str) -> Email:
    admin_url = url_for(base_url, "/admin")
    message = f"{tier_label} accepted a request using the configured token. GiftGoblin has resumed using it."
    text = _text(
        f"Hi {name},",
        message,
        f"Admin panel: {admin_url}" if admin_url else "Open the Admin panel to check.",
        "GiftGoblin",
    )
    content = frag(
        heading(f"{tier_label} is working again", "The page-reading service has recovered."),
        p("Hi ", b(name), ","),
        p(message),
        buttons(("Open Admin Panel", admin_url)),
    )
    return Email(f"GiftGoblin: {tier_label} is working again", text, wrap(content, base_url))


class DigestEntry(NamedTuple):
    person: str
    wishlist_id: int
    wishlist_name: str
    added: int
    updated: int


def _digest_change(added: int, updated: int) -> str:
    parts = []
    if added:
        parts.append(f"added {_plural(added, 'item')}")
    if updated:
        parts.append(f"updated {_plural(updated, 'item')}")
    return " and ".join(parts)


def digest_email(name: str, entries: Sequence[DigestEntry], base_url: str) -> Email:
    lines, rows = [], []
    for e in entries:
        change = _digest_change(e.added, e.updated)
        url = wishlist_url(base_url, e.wishlist_id)
        lines.append(f"  - {e.person} {change} on “{e.wishlist_name}”" + (f" ({url})" if url else ""))
        rows.append(frag(b(e.person), f" {change} on ", link(f"“{e.wishlist_name}”", url)))
    text = _text(
        f"Hi {name},",
        "Here's what your group members have been up to in the last 24 hours:",
        "\n".join(lines),
        f"See what's new: {url_for(base_url)}" if url_for(base_url) else "Log in to GiftGoblin to see what's new!",
        "Happy gifting!\n— GiftGoblin",
    )
    content = frag(
        Safe(
            '<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">&#128203; Today&#8217;s Wishlist Updates</h2>'
            '<p style="margin:0 0 24px;font-size:15px;color:#6b7280">Here&#8217;s what your group members have been up to in the last 24 hours.</p>'
        ),
        p("Hi ", b(name), ","),
        box(list_rows(rows), padding="4px 20px"),
        button("See What’s New", url_for(base_url)),
    )
    return Email("GiftGoblin — Today's Wishlist Updates", text, wrap(content, base_url))


def birthday_email(person_name: str, days: int, wishlists: Sequence[tuple], base_url: str) -> Email:
    if days == 0:
        timing_text = "today"
        timing_display = "Today is their birthday! &#127874;"
        badge_bg, badge_fg, badge = "#fef3c7", "#92400e", "&#127874; Today!"
    elif days == 1:
        timing_text = "tomorrow"
        timing_display = "Their birthday is tomorrow &#127881;"
        badge_bg, badge_fg, badge = "#fef3c7", "#92400e", "&#127881; Tomorrow"
    else:
        timing_text = f"in {days} days"
        timing_display = f"Their birthday is in {days} days &#128197;"
        badge_bg, badge_fg, badge = "#f0fdf4", "#15803d", f"&#128197; In {days} days"

    home = url_for(base_url)
    text_lines = [f"{person_name}'s birthday is {timing_text}!"]
    if wishlists:
        text_lines.append("Their wishlists:\n" + "\n".join(
            f"  • {n}" + (f": {wishlist_url(base_url, i)}" if base_url else "") for i, n in wishlists
        ))
    else:
        text_lines.append("They haven't shared a wishlist with you yet.")
    if home:
        text_lines.append(f"Open GiftGoblin: {home}")
    else:
        text_lines.append("Don't forget to check their wishlist on GiftGoblin!")

    if wishlists:
        lists_block = frag(
            Safe('<p style="margin:20px 0 8px;font-size:15px;font-weight:600;color:#111827">Their wishlists</p>'),
            box(list_rows([link(n, wishlist_url(base_url, i)) for i, n in wishlists]), padding="4px 20px"),
        )
    else:
        lists_block = p("They haven't shared a wishlist with you yet.", muted=True)

    content = frag(
        Safe(
            '<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">&#127874; Birthday Reminder</h2>'
            '<p style="margin:0 0 24px;font-size:15px;color:#6b7280">Someone in your group has a birthday coming up!</p>'
        ),
        box(
            Safe(f'<p style="margin:0 0 10px;font-size:18px;font-weight:700;color:#111827">{esc(person_name)}</p>'),
            Safe(f'<p style="margin:0 0 16px;font-size:15px;color:#374151">{timing_display}</p>'),
            Safe(
                '<table cellpadding="0" cellspacing="0" border="0"><tr>'
                f'<td style="background:{badge_bg};color:{badge_fg};padding:5px 14px;border-radius:20px;'
                f'font-size:13px;font-weight:600">{badge}</td></tr></table>'
            ),
            padding="24px",
        ),
        lists_block,
        button("Open GiftGoblin", home),
    )
    return Email(f"Birthday Reminder: {person_name}", _text(*text_lines, "— GiftGoblin"), wrap(content, base_url))


def price_drop_email(
    name: str,
    title: str,
    old_price: float,
    new_price: float,
    currency_symbol: str,
    store_url: Optional[str],
    wishlist_id: Optional[int],
    item_id: Optional[int],
    base_url: str,
) -> Email:
    savings = old_price - new_price
    percent = (savings / old_price) * 100 if old_price else 0.0
    app_link = item_url(base_url, wishlist_id, item_id) if wishlist_id is not None and item_id is not None else ""

    lines = [
        f"  {title}",
        f"  Was: {currency_symbol}{old_price:.2f}",
        f"  Now: {currency_symbol}{new_price:.2f}",
        f"  Saving: {currency_symbol}{savings:.2f} ({percent:.1f}% off)",
    ]
    links = []
    if app_link:
        links.append(f"View in GiftGoblin: {app_link}")
    if store_url:
        links.append(f"View the item: {store_url}")
    text = _text(
        f"Hi {name},",
        "Good news! An item on your watchlist has dropped in price.",
        "\n".join(lines),
        "\n".join(links),
        "Happy gifting!\n— GiftGoblin",
    )
    content = frag(
        Safe(
            '<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">&#128176; Price Drop Alert!</h2>'
            '<p style="margin:0 0 24px;font-size:15px;color:#6b7280">Good news &#8212; an item on your watchlist just got cheaper.</p>'
        ),
        p("Hi ", b(name), ","),
        box(
            Safe(f'<p style="margin:0 0 16px;font-size:16px;font-weight:600;color:#111827">{esc(title)}</p>'),
            Safe(
                '<table cellpadding="0" cellspacing="0" border="0">'
                '<tr><td style="font-size:14px;color:#9ca3af;padding-right:16px;padding-bottom:6px">Was</td>'
                f'<td style="font-size:14px;color:#9ca3af;text-decoration:line-through;padding-bottom:6px">{esc(currency_symbol)}{old_price:.2f}</td></tr>'
                '<tr><td style="font-size:20px;font-weight:700;color:#16a34a;padding-right:16px">Now</td>'
                f'<td style="font-size:20px;font-weight:700;color:#16a34a">{esc(currency_symbol)}{new_price:.2f}</td></tr></table>'
            ),
            Safe(
                '<table cellpadding="0" cellspacing="0" border="0" style="margin-top:14px"><tr>'
                '<td style="background:#dcfce7;color:#15803d;padding:5px 14px;border-radius:20px;font-size:13px;font-weight:600">'
                f"Save {esc(currency_symbol)}{savings:.2f} &#8212; {percent:.1f}% off</td></tr></table>"
            ),
            padding="20px 24px",
        ),
        button("View in GiftGoblin", app_link),
        button("View Item", store_url or "", secondary=bool(app_link)),
    )
    return Email(f"Price Drop: {title}", text, wrap(content, base_url))


class ReservedRow(NamedTuple):
    title: str
    owner_name: str
    wishlist_name: str
    wishlist_id: int
    item_id: int
    reserved_on: str


def reserved_items_email(name: str, rows: Sequence[ReservedRow], base_url: str) -> Email:
    count = len(rows)
    lines = []
    for r in rows:
        url = item_url(base_url, r.wishlist_id, r.item_id)
        lines.append(
            f"  • {r.title} (from {r.owner_name}'s \"{r.wishlist_name}\", reserved {r.reserved_on})"
            + (f"\n    {url}" if url else "")
        )
    text = _text(
        f"Hi {name},",
        f"You have {_plural(count, 'item')} reserved on GiftGoblin that you haven't purchased yet:",
        "\n".join(lines),
        "If you've already bought these, mark them as purchased so others know!",
        "— GiftGoblin",
    )
    cell = "padding:10px 16px;font-size:14px;color:#374151;border-bottom:1px solid #f3f4f6"
    head = "padding:10px 16px;text-align:left;font-size:13px;font-weight:600;color:#6b7280;background:#f3f4f6"
    body = "".join(
        "<tr>"
        f'<td style="{cell}">{link(r.title, item_url(base_url, r.wishlist_id, r.item_id))}</td>'
        f'<td style="{cell}">{esc(r.owner_name)}&rsquo;s &ldquo;{link(r.wishlist_name, wishlist_url(base_url, r.wishlist_id))}&rdquo;</td>'
        f'<td style="{cell};color:#6b7280;white-space:nowrap">{esc(r.reserved_on)}</td>'
        "</tr>"
        for r in rows
    )
    table = Safe(
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:10px;margin:0 0 20px">'
        f'<tr><th style="{head}">Item</th><th style="{head}">Wishlist</th><th style="{head}">Reserved</th></tr>{body}</table>'
    )
    verb = "haven&#8217;t" if count != 1 else "hasn&#8217;t"
    content = frag(
        Safe(
            '<h2 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#111827">&#127873; Reserved Items Reminder</h2>'
            '<p style="margin:0 0 24px;font-size:15px;color:#6b7280">Don&#8217;t forget to mark gifts as purchased!</p>'
        ),
        p("Hi ", b(name), ","),
        Safe(
            f'<p style="margin:0 0 20px;font-size:15px;color:#374151">You have <strong>{_plural(count, "reserved item")}</strong> '
            f"that {verb} been marked as purchased yet:</p>"
        ),
        table,
        p("If you’ve already bought these, open the item and mark it as purchased so the wishlist owner knows."),
        button("Open GiftGoblin", url_for(base_url)),
    )
    return Email(
        "Your Reserved Items — GiftGoblin",
        text,
        wrap(content, base_url, "You can turn off these reminders in your notification settings."),
    )


def bug_status_email(
    name: str,
    type_label: str,
    status: str,
    summary: str,
    resolution_note: Optional[str],
    base_url: str,
    title: str,
) -> Email:
    settings_url = url_for(base_url, "/settings")
    note_text = f"Resolution note:\n{resolution_note}" if resolution_note else ""
    text = _text(
        f"Hi {name},",
        f"Your {type_label} has been marked as {status}.",
        f"Report: {summary}",
        note_text,
        f"You can view your notifications at {settings_url}" if settings_url else "",
        "— GiftGoblin",
    )
    content = frag(
        heading("Report Update", f"Your {type_label} has been {status}.", "&#9989;"),
        p("Hi ", b(name), ","),
        p("Your ", b(type_label), " has been marked as ", b(status), "."),
        box(Safe(f'<p style="margin:0;font-size:15px;color:#374151"><em>{esc(summary)}</em></p>')),
        Safe(
            f'<p style="margin:16px 0 6px;font-size:14px;font-weight:600;color:#111827">Resolution note</p>'
            f'<p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.5">{esc(resolution_note)}</p>'
        ) if resolution_note else Safe(""),
        button("View in Settings", settings_url),
    )
    return Email(f"GiftGoblin — {title}", text, wrap(content, base_url))


def group_invite_email(invitee: str, inviter: str, group_name: str, base_url: str) -> Email:
    settings_url = url_for(base_url, "/settings")
    text = _text(
        f"Hi {invitee},",
        f"{inviter} has invited you to join the group \"{group_name}\" on GiftGoblin.",
        f"Accept or decline the invitation from your Settings page: {settings_url}" if settings_url
        else "Log in to accept or decline the invitation from your Settings page.",
        "Happy gifting!\n— GiftGoblin",
    )
    content = frag(
        heading("Group Invitation", f"{inviter} wants you in their group.", "&#127873;"),
        p("Hi ", b(invitee), ","),
        p(b(inviter), " has invited you to join the group ", b(group_name), " on GiftGoblin."),
        p("Accept or decline the invitation from your Settings page."),
        button("View Invitation", settings_url),
    )
    return Email(f"You've been invited to '{group_name}' on GiftGoblin", text, wrap(content, base_url))


def test_email(host: str, port: int, from_address: str, to_address: str, base_url: str) -> Email:
    admin_url = url_for(base_url, "/admin")
    text = _text(
        "This is a test email from GiftGoblin. Your email settings are working.",
        f"SMTP server: {host}:{port}\nSent from: {from_address}\nSent to: {to_address}",
        "You received this because an admin pressed \"Send test email\" in the Admin panel, under the email settings.",
        f"Admin panel: {admin_url}" if admin_url else "",
        "— GiftGoblin",
    )
    rows = [
        frag(b("SMTP server: "), f"{host}:{port}"),
        frag(b("Sent from: "), from_address),
        frag(b("Sent to: "), to_address),
    ]
    content = frag(
        heading("Test Email", "Your email settings are working.", "&#9989;"),
        p("This is a test email from GiftGoblin. If you can read this, GiftGoblin can send email."),
        box(list_rows(rows), padding="4px 20px"),
        p(
            "You received this because an admin pressed ", b("Send test email"),
            " in the Admin panel, under the email settings.",
            muted=True, small=True,
        ),
        button("Open Admin Panel", admin_url),
    )
    return Email("GiftGoblin test email", text, wrap(content, base_url))


def simple_email(
    subject: str,
    title: str,
    paragraphs: Sequence[str],
    base_url: str,
    button_label: Optional[str] = None,
    button_url: Optional[str] = None,
    link_line: Optional[str] = None,
) -> Email:
    blocks = [title, *paragraphs]
    if button_url:
        blocks.append(f"{link_line or button_label}: {button_url}")
    blocks.append("GiftGoblin")
    content = frag(
        heading(title),
        *[p(t) for t in paragraphs],
        button(button_label or "", button_url or ""),
    )
    return Email(subject, "\n\n".join(blocks), wrap(content, base_url))


def group_added_email(name: str, adder: str, group_name: str, base_url: str) -> Email:
    groups_url = url_for(base_url, "/groups")
    text = _text(
        f"Hi {name},",
        f"{adder} added you to the group \"{group_name}\" on GiftGoblin.",
        "You can now see wishlists shared with this group.",
        f"Open your groups: {groups_url}" if groups_url else "",
        "— GiftGoblin",
    )
    content = frag(
        heading("You’ve Been Added to a Group", None, "&#127881;"),
        p("Hi ", b(name), ","),
        p(b(adder), " added you to the group ", b(group_name), " on GiftGoblin."),
        p("You can now see wishlists shared with this group."),
        button("View My Groups", groups_url),
    )
    return Email(f"You've been added to \"{group_name}\" on GiftGoblin", text, wrap(content, base_url))


def new_report_admin_email(
    type_label: str,
    is_bug: bool,
    reporter: str,
    summary: str,
    description: str,
    page_url: Optional[str],
    base_url: str,
) -> Email:
    admin_url = url_for(base_url, "/admin")
    accent = "#ef4444" if is_bug else GREEN
    icon = "&#128027;" if is_bug else "&#10024;"
    page_text = f"Page: {page_url}" if page_url else ""
    text = _text(
        f"New {type_label} submitted on GiftGoblin",
        f"From: {reporter}\nSummary: {summary}",
        f"Description:\n{description}",
        page_text,
        f"View all reports: {admin_url}" if admin_url else "",
        "— GiftGoblin",
    )
    page_block = (
        p("Page: ", link(page_url, page_url), muted=True, small=True) if page_url and page_url.startswith(("http://", "https://"))
        else (p(f"Page: {page_url}", muted=True, small=True) if page_url else Safe(""))
    )
    content = frag(
        heading(f"New {type_label.capitalize()}", f"Submitted by {reporter}", icon),
        p(b("Summary: "), summary),
        Safe(
            f'<div style="background:#f9fafb;border-left:3px solid {accent};padding:12px 16px;border-radius:4px;margin:0 0 16px">'
            f'<pre style="white-space:pre-wrap;font-family:inherit;font-size:15px;color:#374151;margin:0">{esc(description)}</pre></div>'
        ),
        page_block,
        button("View in Admin Panel", admin_url),
    )
    return Email(f"[GiftGoblin] New {type_label}: {summary}", text, wrap(content, base_url))


def login_notification_email(username: str, email: str, login_time: str, ip: str, base_url: str) -> Email:
    text = _text(
        "A user has logged in to GiftGoblin.",
        f"Username: {username}\nEmail:    {email}\nTime:     {login_time}\nIP:       {ip}",
        "— GiftGoblin",
    )
    rows = [
        frag(b("Username: "), username),
        frag(b("Email: "), email),
        frag(b("Time: "), login_time),
        frag(b("IP: "), ip),
    ]
    content = frag(
        heading("Login Notification", "A user has logged in to GiftGoblin.", "&#128273;"),
        box(list_rows(rows), padding="4px 20px"),
        button("Open Admin Panel", url_for(base_url, "/admin")),
    )
    return Email(f"[GiftGoblin] Login: {username}", text, wrap(content, base_url))
