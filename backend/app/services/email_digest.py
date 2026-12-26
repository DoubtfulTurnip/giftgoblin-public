"""Batch non-urgent fetch and price notifications per account.

New entries wait for the next daily 12:00 UTC digest; hourly retries only send
unsent notices. No SMTP send occurs while a fetch job is creating notices.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import logging
from sqlalchemy.exc import IntegrityError

from app.core.email_templates import Email, Safe, box, button, esc, frag, heading, p, wrap
from app.models.email_digest import EmailDigestNotice
from app.models.user import User
from app.models.wishlist import Item, ItemWatch
from app.core.groups import wishlists_visible_to

logger = logging.getLogger(__name__)
MAX_ENTRIES = 150
MAX_BODY = 5000


def _due(now):
    candidate = now.replace(hour=12, minute=0, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


def enqueue(db, user_id, mail, *, audience, item_id=None, event_key="", now=None):
    """Attach a deduplicated notice to the caller's transaction."""
    now = now or datetime.now(timezone.utc)
    due = _due(now)
    key = sha256(f"{audience}:{item_id}:{event_key}:{due.date()}".encode()).hexdigest()
    if db.query(EmailDigestNotice.id).filter_by(user_id=user_id, dedupe_key=key).first():
        return False
    try:
        with db.begin_nested():
            db.add(EmailDigestNotice(user_id=user_id, item_id=item_id, audience=audience,
                dedupe_key=key, subject=mail.subject[:300], body=mail.text[:MAX_BODY],
                created_at=now, due_at=due))
            db.flush()
    except IntegrityError:
        # A concurrent job can safely enqueue the same notice once.
        if db.query(EmailDigestNotice.id).filter_by(user_id=user_id, dedupe_key=key).first():
            return False
        raise
    return True


def _trim_body(text):
    blocks = text.strip().split("\n\n")
    if blocks and blocks[0].startswith("Hi "):
        blocks = blocks[1:]
    if blocks and blocks[-1] in ("GiftGoblin", "Happy gifting!\n- GiftGoblin"):
        blocks = blocks[:-1]
    return "\n\n".join(blocks)


def grouped_mail(name, title, entries, base_url):
    entries = list(entries)
    shown = entries[:MAX_ENTRIES]
    sections = []
    lines = [f"Hi {name},", f"{len(entries)} updates in this digest."]
    for mail in shown:
        subject = mail.subject.removeprefix("GiftGoblin: ")
        body = _trim_body(mail.text)
        lines.append(f"{subject}\n{body}")
        # The body is plain text from existing templates; escape every character.
        sections.append(box(p(subject), Safe(
            f'<div style="white-space:pre-wrap;color:#374151;font-size:14px;line-height:1.5;overflow-wrap:anywhere">{esc(body)}</div>'
        )))
    if len(entries) > len(shown):
        # Include every remaining entry by title in this same message rather
        # than send another email or silently omit it.
        summary = f"{len(entries) - len(shown)} additional updates (details in GiftGoblin):"
        titles = [mail.subject.removeprefix("GiftGoblin: ")[:300] for mail in entries[len(shown):]]
        lines.extend([summary, "\n".join(f"• {title}" for title in titles)])
        sections.append(box(p(summary), Safe(
            '<ul>' + ''.join(f'<li>{esc(title)}</li>' for title in titles) + '</ul>'
        )))
    lines.append("GiftGoblin")
    content = frag(heading(title, f"{len(entries)} updates"), p(f"Hi {name},"), *sections, button("Open GiftGoblin", base_url))
    return Email(f"GiftGoblin: {title} ({len(entries)})", "\n\n".join(lines) + "\n", wrap(content, base_url))


def _allowed(db, user, row):
    if row.audience == "admin":
        return bool(user.is_admin)
    if row.audience == "watcher" and row.item_id:
        item = db.get(Item, row.item_id)
        if item is None or not db.query(ItemWatch.id).filter_by(item_id=item.id, user_id=user.id).first():
            return False
        return any(wl.id == item.wishlist_id for wl in wishlists_visible_to(db, item.wishlist.owner_id, user.id))
    return False


def flush(db, sender, base_url, now=None):
    now = now or datetime.now(timezone.utc)
    candidates = [row[0] for row in db.query(EmailDigestNotice.user_id).filter(
        EmailDigestNotice.sent_at.is_(None), EmailDigestNotice.due_at <= now
    ).distinct().all()]
    emails = failed = suppressed = 0
    for uid in candidates:
        # Serialize overlapping beat deliveries per account. Never combine accounts.
        user = db.query(User).filter(User.id == uid).with_for_update(skip_locked=True).first()
        if not user:
            db.rollback()
            continue
        rows = db.query(EmailDigestNotice).filter(
            EmailDigestNotice.user_id == uid, EmailDigestNotice.sent_at.is_(None),
            EmailDigestNotice.due_at <= now,
        ).order_by(EmailDigestNotice.due_at, EmailDigestNotice.id).all()
        accepted = []
        for row in rows:
            if user.is_active and user.email and _allowed(db, user, row):
                accepted.append(row)
            else:
                row.sent_at, row.subject, row.body = now, "", ""
                suppressed += 1
        if accepted:
            mail = grouped_mail(user.full_name or user.username, "Your shopping updates", [
                Email(row.subject, row.body, "") for row in accepted
            ], base_url)
            try:
                success = sender(user.email, mail.subject, mail.text, mail.html)
            except Exception:
                success = False
            if success:
                for row in accepted:
                    row.sent_at, row.subject, row.body = now, "", ""
                emails += 1
            else:
                failed += 1
                logger.warning("Digest delivery failed; retained unsent notices for retry")
        db.commit()
    db.query(EmailDigestNotice).filter(
        EmailDigestNotice.sent_at.isnot(None), EmailDigestNotice.sent_at < now - timedelta(days=14)
    ).delete(synchronize_session=False)
    db.commit()
    return {"emails": emails, "failed": failed, "suppressed": suppressed}
