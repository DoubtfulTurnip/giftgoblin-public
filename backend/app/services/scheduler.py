"""
Scheduler service for periodic tasks
"""
from celery import shared_task
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


def setup_periodic_tasks():
    """
    Setup periodic tasks for the application
    Called on application startup
    """
    logger.info("Periodic tasks configured via Celery Beat")


@shared_task
def check_birthdays():
    """
    Award 'Birthday Star' to all users whose birthday is today.
    Runs daily at 8 AM — covers users who don't log in on their birthday.
    """
    from app.core.database import SessionLocal
    from app.models.user import User
    from app.services.achievement_service import check_birthday_achievement

    logger.info("Running daily birthday achievement check")
    db = SessionLocal()
    awarded = 0
    try:
        users_with_bday = db.query(User).filter(User.birthday.isnot(None)).all()
        for user in users_with_bday:
            results = check_birthday_achievement(db, user.id)
            if results:
                awarded += 1
    except Exception as exc:
        logger.error("Birthday achievement check failed: %s", exc)
    finally:
        db.close()

    logger.info("Birthday Star awarded to %d user(s)", awarded)
    return {"awarded": awarded}


@shared_task
def check_sale_items():
    """
    Check for items on sale and notify users
    Runs every 3 hours
    """
    # TODO: Implement sale checking
    logger.info("Checking for items on sale")
    return {"status": "pending"}


@shared_task
def send_reservation_reminders():
    """
    Weekly digest: remind users of items they've reserved but not yet purchased.
    Runs every Monday at 9 AM.
    """
    from app.core.database import SessionLocal
    from app.models.wishlist import ItemReservation, Item, WishList
    from app.models.user import User
    from app.core.mailer import send_email
    from app.core.config import settings
    from app.core.email_templates import ReservedRow, reserved_items_email

    logger.info("Sending reservation reminder emails")
    db = SessionLocal()
    sent_count = 0
    try:
        # Fetch all active reservations with related data eagerly
        reservations = (
            db.query(ItemReservation)
            .join(Item, Item.id == ItemReservation.item_id)
            .join(WishList, WishList.id == Item.wishlist_id)
            .all()
        )

        # Group by user_id
        by_user: dict = {}
        for r in reservations:
            by_user.setdefault(r.user_id, []).append(r)

        for user_id, user_reservations in by_user.items():
            user = db.query(User).filter(User.id == user_id).first()
            if not user or not user.email:
                continue
            if not user.notify_reservation_reminders:
                continue

            rows = []
            for r in user_reservations:
                item = r.item
                wishlist = item.wishlist
                owner = db.query(User).filter(User.id == wishlist.owner_id).first()
                rows.append(ReservedRow(
                    title=item.title,
                    owner_name=(owner.full_name or owner.username) if owner else "Unknown",
                    wishlist_name=wishlist.name,
                    wishlist_id=wishlist.id,
                    item_id=item.id,
                    reserved_on=r.created_at.strftime("%d %b %Y") if r.created_at else "Unknown",
                ))

            mail = reserved_items_email(user.full_name or user.username, rows, settings.FRONTEND_URL)
            send_email(user.email, mail.subject, mail.text, mail.html)
            sent_count += 1

    finally:
        db.close()

    logger.info(f"Reservation reminders sent to {sent_count} users")
    return {"sent": sent_count}


@shared_task
def run_scheduled_backup_if_due():
    """
    Check the DB backup_schedule setting and create a backup if one is due.
    Runs daily at 02:00 UTC via Celery beat.
    """
    import os
    import subprocess
    import tarfile
    from datetime import datetime, timedelta, timezone
    from urllib.parse import urlparse

    from app.core.database import SessionLocal
    from app.models.app_settings import AppSettings

    logger.info("Checking if scheduled backup is due")
    db = SessionLocal()
    try:
        app_settings = db.query(AppSettings).first()
        schedule = app_settings.backup_schedule if app_settings else "disabled"

        if schedule == "disabled":
            logger.info("Backup schedule is disabled — skipping")
            return {"skipped": True, "reason": "disabled"}

        # Determine the minimum age of the most recent backup
        thresholds = {
            "daily": timedelta(hours=23),
            "weekly": timedelta(days=6, hours=23),
            "monthly": timedelta(days=29),
        }
        threshold = thresholds.get(schedule, timedelta(hours=23))

        # Find the most recent backup file
        backup_dir = "/app/backups"
        os.makedirs(backup_dir, exist_ok=True)
        try:
            backups = sorted(
                [f for f in os.listdir(backup_dir) if f.endswith(".tar.gz")],
                reverse=True,
            )
        except OSError:
            backups = []

        if backups:
            latest = backups[0]
            mtime = os.path.getmtime(os.path.join(backup_dir, latest))
            age = datetime.now(timezone.utc) - datetime.fromtimestamp(mtime, tz=timezone.utc)
            if age < threshold:
                logger.info("Most recent backup is %s old — not yet due", age)
                return {"skipped": True, "reason": "not_due", "age_seconds": age.total_seconds()}

        # Perform the backup
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = f"{backup_dir}/giftgoblin_backup_{timestamp}.sql"
        tar_file = f"{backup_dir}/giftgoblin_backup_{timestamp}.tar.gz"

        db_url = os.environ.get("DATABASE_URL", "")
        if not db_url:
            logger.error("DATABASE_URL not set — cannot create backup")
            return {"error": "no_database_url"}

        parsed = urlparse(db_url)
        db_user = parsed.username or ""
        db_password = parsed.password or ""
        db_host = parsed.hostname or "localhost"
        db_port = str(parsed.port or 5432)
        db_name = (parsed.path or "").lstrip("/")

        env = os.environ.copy()
        env["PGPASSWORD"] = db_password

        result = subprocess.run(
            ["pg_dump", "-h", db_host, "-p", db_port, "-U", db_user, "-d", db_name, "-f", backup_file],
            env=env, capture_output=True, text=True,
        )
        if result.returncode != 0:
            logger.error("Scheduled backup pg_dump failed: %s", result.stderr)
            return {"error": "pg_dump_failed"}

        with tarfile.open(tar_file, "w:gz") as tar:
            tar.add(backup_file, arcname=os.path.basename(backup_file))
        os.remove(backup_file)

        filename = os.path.basename(tar_file)
        logger.info("Scheduled backup created: %s", filename)
        return {"created": filename}

    except Exception as exc:
        logger.error("Scheduled backup task failed: %s", exc)
        return {"error": str(exc)}
    finally:
        db.close()


def get_users_with_birthdays_soon(days_ahead: int = 7):
    """
    Get users with birthdays in the next N days
    """
    # TODO: Implement birthday lookup
    pass


def get_items_on_sale():
    """
    Get items that are currently on sale
    """
    # TODO: Implement sale item lookup
    pass
