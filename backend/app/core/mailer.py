"""
Thin synchronous email helper used throughout the backend.
Uses smtplib so it works without Celery. Settings come from the environment first,
then from the admin panel (see app.core.managed_settings).
"""
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.database import SessionLocal
from app.core.managed_settings import SmtpConfig, get_smtp_config

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 10


def _load_config() -> SmtpConfig:
    db = SessionLocal()
    try:
        return get_smtp_config(db)
    finally:
        db.close()


def send_email_detailed(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    config: SmtpConfig | None = None,
) -> tuple[bool, str]:
    cfg = config or _load_config()
    if not cfg.enabled:
        return False, "Email is not configured"

    sender = cfg.from_email or cfg.user
    if not sender:
        return False, "Set a From address (or an SMTP username) so emails have a sender"
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"GiftGoblin <{sender}>"
    msg["To"] = to_email
    msg.attach(MIMEText(text_body, "plain"))
    if html_body:
        msg.attach(MIMEText(html_body, "html"))

    try:
        if cfg.port == 465:
            server = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=SMTP_TIMEOUT_SECONDS)
        else:
            server = smtplib.SMTP(cfg.host, cfg.port, timeout=SMTP_TIMEOUT_SECONDS)
        with server:
            server.ehlo()
            if cfg.port != 465 and server.has_extn("starttls"):
                server.starttls()
                server.ehlo()
            if cfg.user and cfg.password:
                server.login(cfg.user, cfg.password)
            server.sendmail(sender, to_email, msg.as_string())
    except Exception as exc:
        logger.error("Failed to send email to %s: %s", to_email, exc)
        return False, str(exc) or exc.__class__.__name__

    logger.info("Email sent to %s: %s", to_email, subject)
    return True, "Sent"


def send_email(to_email: str, subject: str, text_body: str, html_body: str | None = None) -> bool:
    """Send an email. Returns True on success, False if email is not configured or sending fails."""
    ok, _ = send_email_detailed(to_email, subject, text_body, html_body)
    return ok
