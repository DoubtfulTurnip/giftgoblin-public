"""Bug report and feature request endpoints."""
import threading
import re
from urllib.parse import urlsplit
from typing import Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Form, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func as sqlfunc

from app.core.database import get_db
from app.core.security import get_current_user, get_optional_current_user
from app.models.bug_report import BugReport
from app.models.bug_vote import BugVote
from app.models.notification import Notification
from app.models.user import User
from app.core.mailer import send_email
from app.core.email_templates import bug_status_email, simple_email, url_for
from app.services.email_digest import enqueue
from app.core.config import settings

router = APIRouter()

VALID_STATUSES = ("open", "in_progress", "resolved", "closed")


_STATIC_FEEDBACK_PAGES = {
    "/", "/setup", "/login", "/oauth/callback", "/register", "/local-login",
    "/dashboard", "/wishlists", "/shared", "/price-tracker", "/achievements",
    "/settings", "/admin", "/groups", "/events", "/santa",
}
_FEEDBACK_ROUTE_PATTERNS = (
    (r"/invite/[^/]+", "/invite/:token"),
    (r"/share/[^/]+", "/share/:token"),
    (r"/santa/join/[^/]+", "/santa/join/:token"),
    (r"/santa/me/[^/]+", "/santa/me/:token"),
    (r"/wishlists/[^/]+", "/wishlists/:id"),
    (r"/santa/open/[^/]+/[^/]+", "/santa/open/:groupId/:eventId"),
    (r"/groups/[^/]+/secret-santa/[^/]+", "/groups/:groupId/secret-santa/:eventId"),
)


def _feedback_page(value: Optional[str]) -> Optional[str]:
    """Record only a route label, never origin, bearer link, query or fragment."""
    if not value:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in ("", "http", "https"):
        return None
    path = parsed.path.rstrip("/") or "/"
    if path in _STATIC_FEEDBACK_PAGES:
        return path
    for pattern, label in _FEEDBACK_ROUTE_PATTERNS:
        if re.fullmatch(pattern, path):
            return label
    return None


@router.post("/bugs")
def submit_report(
    description: str = Form(..., max_length=5000),
    title: Optional[str] = Form(None, max_length=200),
    report_type: str = Form("bug"),
    page_url: Optional[str] = Form(None, max_length=8192),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Submit a bug report or feature request."""
    if not description.strip():
        raise HTTPException(status_code=422, detail="Description is required")
    if report_type not in ("bug", "feature"):
        report_type = "bug"
    report = BugReport(
        title=title.strip() if title and title.strip() else None,
        description=description.strip(),
        report_type=report_type,
        page_url=_feedback_page(page_url),
        user_id=current_user.id if current_user else None,
        username=current_user.username if current_user else "Anonymous",
        status="open",
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    # Notify all admin users: in-app notification + email
    admins = db.query(User).filter(User.is_admin == True).all()
    type_label = "Bug Report" if report_type == "bug" else "Feature Request"
    reporter_name = current_user.username if current_user else "Anonymous"
    summary = report.title or (report.description[:80] + ("…" if len(report.description) > 80 else ""))

    for admin in admins:
        # In-app bell notification (admin-only)
        db.add(Notification(
            user_id=admin.id,
            title=f"New {type_label} from {reporter_name}",
            body=summary,
            link="/admin",
        ))

    db.commit()

    # Report descriptions stay in the admin panel; batch summaries without
    # copying user-provided free text or page data into the outbound queue.
    for admin in admins:
        if admin.is_active and admin.email:
            mail = simple_email(
                f"New {type_label} #{report.id}",
                f"New {type_label}",
                [f"Report #{report.id} was submitted.", "Open the Admin panel to read the report."],
                settings.FRONTEND_URL,
                "Open Admin panel",
                url_for(settings.FRONTEND_URL, "/admin"),
            )
            enqueue(db, admin.id, mail, audience="admin", event_key=f"feedback-{report.id}")
    db.commit()

    # Award achievement to authenticated users who submit reports
    if current_user:
        try:
            from app.services.achievement_service import (
                check_bug_report_achievement, check_feature_request_achievement,
                check_persistent_reporter_achievement
            )
            if report_type == "bug":
                check_bug_report_achievement(db, current_user.id)
            else:
                check_feature_request_achievement(db, current_user.id)
            check_persistent_reporter_achievement(db, current_user.id)
        except Exception:
            pass

    return {"message": "Report submitted. Thank you!"}


@router.get("/bugs/public")
def list_public_bugs(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List open and in-progress reports without any reporter info (public)."""
    reports = (
        db.query(BugReport)
        .filter(BugReport.status.in_(["open", "in_progress"]))
        .order_by(BugReport.created_at.desc())
        .all()
    )
    user_votes: set = set()
    if current_user:
        user_votes = {
            v.bug_report_id
            for v in db.query(BugVote).filter(BugVote.user_id == current_user.id).all()
        }
    return [
        {
            "id": r.id,
            "title": r.title,
            "description": r.description,
            "report_type": r.report_type,
            "status": r.status,
            "created_at": r.created_at,
            "vote_count": len(r.votes),
            "my_vote": r.id in user_votes,
        }
        for r in reports
    ]


@router.get("/admin/bugs")
def list_reports(
    status: Optional[str] = None,
    report_type: Optional[str] = None,
    sort_by: str = Query("created_at", pattern="^(created_at|votes)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all reports. Admin only. sort_by: created_at (default) or votes."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    query = db.query(BugReport)
    if status:
        query = query.filter(BugReport.status == status)
    if report_type:
        query = query.filter(BugReport.report_type == report_type)
    if sort_by == "votes":
        vote_count_subq = (
            db.query(BugVote.bug_report_id, sqlfunc.count(BugVote.id).label("vc"))
            .group_by(BugVote.bug_report_id)
            .subquery()
        )
        query = (
            query.outerjoin(vote_count_subq, BugReport.id == vote_count_subq.c.bug_report_id)
            .order_by(sqlfunc.coalesce(vote_count_subq.c.vc, 0).desc(), BugReport.created_at.desc())
        )
    else:
        query = query.order_by(BugReport.created_at.desc())
    reports = query.all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "description": r.description,
            "report_type": r.report_type,
            "username": r.username,
            "page_url": _feedback_page(r.page_url),
            "status": r.status,
            "resolution_note": r.resolution_note,
            "resolved_at": r.resolved_at,
            "created_at": r.created_at,
            "vote_count": len(r.votes),
        }
        for r in reports
    ]


@router.delete("/admin/bugs/{bug_id}")
def delete_report(
    bug_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Permanently delete a closed bug report. Admin only."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    report = db.query(BugReport).filter(BugReport.id == bug_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "closed":
        raise HTTPException(status_code=422, detail="Only closed reports can be deleted")
    db.delete(report)
    db.commit()
    return {"message": "Report deleted"}


@router.patch("/admin/bugs/{bug_id}")
def update_report_status(
    bug_id: int,
    status: str = Form(...),
    resolution_note: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update report status (and optionally resolution note). Admin only."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    report = db.query(BugReport).filter(BugReport.id == bug_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}")

    # Require resolution note when resolving or closing
    if status in ("resolved", "closed") and not (resolution_note and resolution_note.strip()):
        raise HTTPException(status_code=422, detail="A resolution note is required when resolving or closing a report.")

    was_open = report.status not in ("resolved", "closed")
    transitioning_to_done = status in ("resolved", "closed") and was_open

    report.status = status
    if resolution_note and resolution_note.strip():
        report.resolution_note = resolution_note.strip()
    if status in ("resolved", "closed") and not report.resolved_at:
        report.resolved_at = datetime.now(timezone.utc)

    # Notify the original reporter if they are a registered user
    if transitioning_to_done and report.user_id:
        reporter = db.query(User).filter(User.id == report.user_id).first()
        type_label = "bug report" if report.report_type == "bug" else "feature request"
        notif_title = f"Your {type_label} has been {status}"
        notif_body = report.resolution_note or None

        # In-app notification (bell)
        db.add(Notification(
            user_id=report.user_id,
            title=notif_title,
            body=notif_body,
        ))
        db.commit()

        # Email notification
        if reporter and reporter.email:
            summary = report.title or report.description[:80]
            mail = bug_status_email(
                name=reporter.full_name or reporter.username,
                type_label=type_label,
                status=status,
                summary=summary,
                resolution_note=report.resolution_note,
                base_url=settings.FRONTEND_URL,
                title=notif_title,
            )
            send_email(
                to_email=reporter.email,
                subject=mail.subject,
                text_body=mail.text,
                html_body=mail.html,
            )
    else:
        db.commit()

    return {"message": "Status updated"}


@router.post("/bugs/{bug_id}/vote")
def vote_on_report(
    bug_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upvote a bug report or feature request (idempotent)."""
    report = db.query(BugReport).filter(BugReport.id == bug_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    existing = db.query(BugVote).filter(
        BugVote.bug_report_id == bug_id,
        BugVote.user_id == current_user.id,
    ).first()
    is_new_vote = not existing
    if is_new_vote:
        db.add(BugVote(bug_report_id=bug_id, user_id=current_user.id))
        db.commit()
        db.refresh(report)
        # Award 'Community Voice' on first vote ever
        try:
            from app.services.achievement_service import check_vote_achievement
            check_vote_achievement(db, current_user.id)
        except Exception:
            pass
    return {"vote_count": len(report.votes), "my_vote": True}


@router.delete("/bugs/{bug_id}/vote")
def unvote_on_report(
    bug_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove an upvote from a bug report or feature request."""
    report = db.query(BugReport).filter(BugReport.id == bug_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    vote = db.query(BugVote).filter(
        BugVote.bug_report_id == bug_id,
        BugVote.user_id == current_user.id,
    ).first()
    if vote:
        db.delete(vote)
        db.commit()
        db.refresh(report)
    return {"vote_count": len(report.votes), "my_vote": False}
