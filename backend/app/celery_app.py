"""
Celery application configuration for background tasks
"""
from celery import Celery
from celery.schedules import crontab

from app.config import settings

# Create Celery application
celery_app = Celery(
    "giftgoblin",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.services.scraper",
        "app.services.email_service",
        "app.services.scheduler"
    ]
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Pacific/Auckland",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes
    task_soft_time_limit=240,  # 4 minutes
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
)

# Periodic tasks schedule
celery_app.conf.beat_schedule = {
    # Update prices every 6 hours
    "update-item-prices": {
        "task": "app.services.scraper.update_all_item_prices",
        "schedule": crontab(minute=0, hour="*/6"),  # Every 6 hours
    },
    # Check for birthdays daily at 8 AM
    "check-birthdays": {
        "task": "app.services.scheduler.check_birthdays",
        "schedule": crontab(hour=8, minute=0),  # Daily at 8 AM
    },
    # Check for sale items every 3 hours
    "check-sale-items": {
        "task": "app.services.scheduler.check_sale_items",
        "schedule": crontab(minute=0, hour="*/3"),  # Every 3 hours
    },
    # Weekly reservation reminder digest (Monday 9 AM)
    "send-reservation-reminders": {
        "task": "app.services.scheduler.send_reservation_reminders",
        "schedule": crontab(day_of_week=1, hour=9, minute=0),
    },
    # Scheduled database backup — daily at 02:00 UTC (self-filters by DB setting)
    "run-scheduled-backup": {
        "task": "app.services.scheduler.run_scheduled_backup_if_due",
        "schedule": crontab(hour=2, minute=0),
    },
}

if __name__ == "__main__":
    celery_app.start()
