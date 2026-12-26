"""
GiftGoblin database models.
Import all models here to ensure they are registered with SQLAlchemy.
"""
from app.models.notification import Notification
from app.models.email_digest import EmailDigestNotice
from app.models.device_token import DeviceToken
from app.models.web_push_subscription import WebPushSubscription
from app.models.group_share import GroupShare
from app.models.bug_report import BugReport
from app.models.bug_vote import BugVote
from app.models.user import User
from app.models.app_settings import AppSettings
from app.models.wishlist import WishList, Item, Purchase, PriceHistory, SharedList, ShareInvite, ItemWatch
from app.models.achievement import Achievement, UserAchievement
from app.models.group import Group, GroupMember, GroupInvite, SecretSantaOptOut, SecretSantaParticipant, SecretSantaParticipantWishlist

__all__ = [
    "Notification",
    "DeviceToken",
    "WebPushSubscription",
    "GroupShare",
    "BugReport",
    "BugVote",
    "User",
    "AppSettings",
    "WishList",
    "Item",
    "Purchase",
    "PriceHistory",
    "SharedList",
    "ShareInvite",
    "ItemWatch",
    "Achievement",
    "UserAchievement",
    "Group",
    "GroupMember",
    "GroupInvite",
    "SecretSantaOptOut",
    "SecretSantaParticipant",
    "SecretSantaParticipantWishlist",
]
