"""
Email service for notifications
"""
from celery import shared_task
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging

from app.config import settings

logger = logging.getLogger(__name__)


@shared_task
def send_email(to_email: str, subject: str, body: str, html_body: str = None):
    """
    Send email via SMTP
    """
    # TODO: Implement email sending
    logger.info(f"Sending email to {to_email}: {subject}")
    return {"to": to_email, "subject": subject, "status": "pending"}


@shared_task
def send_birthday_reminder(user_id: int):
    """
    Send birthday reminder email
    """
    # TODO: Implement birthday reminder
    logger.info(f"Sending birthday reminder for user {user_id}")
    return {"user_id": user_id, "status": "pending"}


@shared_task
def send_price_drop_alert(item_id: int, user_id: int, old_price: float, new_price: float):
    """
    Send price drop alert email
    """
    # TODO: Implement price drop alert
    logger.info(f"Sending price drop alert for item {item_id} to user {user_id}")
    return {"item_id": item_id, "user_id": user_id, "status": "pending"}


def create_birthday_email(user_name: str, birthday_person: str):
    """
    Create birthday reminder email content
    """
    # TODO: Implement email template
    subject = f"🎂 {birthday_person}'s Birthday is Coming Up!"
    body = f"Hi {user_name},\n\nDon't forget that {birthday_person}'s birthday is coming up soon!\n\nCheck their wishlist on GiftGoblin to find the perfect gift."
    return subject, body


def create_price_drop_email(user_name: str, item_title: str, old_price: float, new_price: float, discount: float):
    """
    Create price drop alert email content
    """
    # TODO: Implement email template
    subject = f"💰 Price Drop Alert: {item_title}"
    body = f"Hi {user_name},\n\nGood news! The price for '{item_title}' has dropped {discount}%!\n\nOld price: ${old_price:.2f}\nNew price: ${new_price:.2f}\n\nCheck it out on GiftGoblin!"
    return subject, body
