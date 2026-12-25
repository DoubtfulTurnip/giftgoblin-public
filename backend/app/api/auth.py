import base64
import hashlib
import hmac
from typing import Optional
import io
import re
from urllib.parse import quote
from datetime import datetime, timedelta

import httpx
import qrcode
from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.bootstrap import seed_achievements_if_needed
from app.core.app_settings import (
    DEFAULT_OAUTH_PROVIDER_NAME,
    get_or_create_app_settings,
    serialize_public_auth_config,
)
from app.core.config import settings
from app.core.managed_settings import get_oauth_config
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_mfa_challenge_token,
    create_oauth_state_token,
    generate_totp_secret,
    get_current_user,
    get_oauth_state_claims,
    get_password_hash,
    get_totp_uri,
    verify_mfa_challenge_token,
    verify_password,
    verify_totp_token,
)
from app.models.user import User
from app.core.mailer import send_email
from app.core.email_templates import login_notification_email
from app.core.limiter import limiter

router = APIRouter()

PKCE_VALUE_RE = re.compile(r"[A-Za-z0-9_-]{43,128}")
MAX_PASSWORD_BYTES = 72


def _notify_admin_of_login(user: User, request: Request) -> None:
    """Fire-and-forget email to ADMIN_EMAIL when any user logs in."""
    import threading
    if not settings.ADMIN_EMAIL or settings.ADMIN_EMAIL.lower() == user.email.lower():
        return  # Don't notify if admin logs in as themselves, or no admin email set
    ip = (request.client.host if request.client else "unknown")
    login_time = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    mail = login_notification_email(user.username, user.email, login_time, ip, settings.FRONTEND_URL)
    threading.Thread(
        target=send_email,
        args=(settings.ADMIN_EMAIL, mail.subject, mail.text, mail.html),
        daemon=True,
    ).start()


def validate_password_length(password: str) -> None:
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Password must be {MAX_PASSWORD_BYTES} bytes or fewer",
        )


def should_grant_admin(db: Session, email: str) -> bool:
    if db.query(User).count() == 0:
        return True
    return bool(settings.ADMIN_EMAIL and email.lower() == settings.ADMIN_EMAIL.lower())


@router.get("/setup/status")
async def setup_status(db: Session = Depends(get_db)):
    """Expose whether first-run setup is still required."""
    user_count = db.query(User).count()
    return {
        "setup_required": user_count == 0,
        "user_count": user_count,
        **serialize_public_auth_config(db),
    }


@router.get("/config")
async def auth_config(db: Session = Depends(get_db)):
    """Public authentication configuration for login and registration flows."""
    return serialize_public_auth_config(db)


@router.post("/setup/initialize")
async def initialize_setup(
    email: str = Form(..., max_length=255),
    username: str = Form(..., max_length=100),
    password: str = Form(...),
    full_name: str = Form(None, max_length=255),
    db: Session = Depends(get_db)
):
    """Create the initial administrator account during first-run setup."""
    if db.query(User).count() > 0:
        raise HTTPException(status_code=400, detail="Initial setup has already been completed")

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="Username already taken")

    validate_password_length(password)

    user = User(
        email=email,
        username=username,
        hashed_password=get_password_hash(password),
        full_name=full_name,
        is_admin=True,
        is_active=True,
    )

    db.add(user)
    db.commit()

    app_settings = get_or_create_app_settings(db)
    # First-run setup is always local-admin-first.
    app_settings.local_login_enabled = True
    app_settings.oauth_login_enabled = False
    app_settings.oauth_provider_name = DEFAULT_OAUTH_PROVIDER_NAME
    app_settings.allow_public_registration = False
    db.add(app_settings)

    seed_achievements_if_needed(db)
    db.commit()
    db.refresh(user)

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "is_admin": user.is_admin
        }
    }


@router.post("/register")
@limiter.limit("5/minute")
async def register(
    request: Request,
    email: str = Form(..., max_length=255),
    username: str = Form(..., max_length=100),
    password: str = Form(...),
    full_name: str = Form(None, max_length=255),
    db: Session = Depends(get_db)
):
    """Register a new user with email/password."""

    app_settings = get_or_create_app_settings(db)
    if not app_settings.local_login_enabled:
        raise HTTPException(status_code=403, detail="Local account registration is disabled")

    if not app_settings.allow_public_registration:
        raise HTTPException(status_code=403, detail="Public registration is disabled")

    # Check if user exists
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    if db.query(User).filter(User.username == username).first():
        raise HTTPException(
            status_code=400,
            detail="Username already taken"
        )

    validate_password_length(password)

    # Create new user
    user = User(
        email=email,
        username=username,
        hashed_password=get_password_hash(password),
        full_name=full_name,
        is_admin=should_grant_admin(db, email)
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {"message": "User created successfully", "user_id": user.id}


@router.post("/login")
@limiter.limit("5/minute")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """Login with email/password."""

    app_settings = get_or_create_app_settings(db)
    if not app_settings.local_login_enabled:
        raise HTTPException(status_code=403, detail="Local login is disabled")

    user = db.query(User).filter(User.email == form_data.username).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account uses SSO login. Please sign in with your SSO provider.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    # Check if MFA is enabled
    if user.mfa_enabled:
        return {
            "mfa_required": True,
            "mfa_challenge_token": create_mfa_challenge_token(user.id),
            "message": "MFA verification required"
        }

    # Update last login
    user.last_login = datetime.utcnow()
    db.commit()

    # Notify admin of login (non-blocking)
    _notify_admin_of_login(user, request)

    # Check birthday achievement (silent — no toast on login response)
    try:
        from app.services.achievement_service import check_birthday_achievement
        check_birthday_achievement(db, user.id)
    except Exception:
        pass

    # Create access token
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "is_admin": user.is_admin
        }
    }


@router.post("/verify-mfa")
@limiter.limit("10/minute")
async def verify_mfa(
    request: Request,
    mfa_challenge_token: str = Form(...),
    token: str = Form(...),
    db: Session = Depends(get_db)
):
    """Verify MFA token and complete login."""
    user_id = verify_mfa_challenge_token(mfa_challenge_token)
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired MFA session. Please log in again.")

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    if not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA not enabled for this user")

    if not verify_totp_token(user.mfa_secret, token):
        raise HTTPException(status_code=400, detail="Invalid MFA token")

    # Update last login
    user.last_login = datetime.utcnow()
    db.commit()

    # Notify admin of login (non-blocking)
    _notify_admin_of_login(user, request)

    # Check birthday achievement (silent — no toast on login response)
    try:
        from app.services.achievement_service import check_birthday_achievement
        check_birthday_achievement(db, user.id)
    except Exception:
        pass

    # Create access token
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "is_admin": user.is_admin
        }
    }


@router.post("/mfa/setup")
async def setup_mfa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Setup MFA for the current user."""
    if current_user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA already enabled")

    # Generate new secret
    secret = generate_totp_secret()
    uri = get_totp_uri(secret, current_user.email)

    # Generate QR code
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(uri)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    qr_code = base64.b64encode(buf.getvalue()).decode()

    # Store secret temporarily (will be confirmed when user verifies)
    current_user.mfa_secret = secret
    db.commit()

    return {
        "secret": secret,
        "qr_code": f"data:image/png;base64,{qr_code}",
        "uri": uri
    }


@router.post("/mfa/enable")
async def enable_mfa(
    token: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Enable MFA after verifying the setup token."""
    if not current_user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA setup not initialized")

    if not verify_totp_token(current_user.mfa_secret, token):
        raise HTTPException(status_code=400, detail="Invalid MFA token")

    current_user.mfa_enabled = True
    db.commit()

    return {"message": "MFA enabled successfully"}


@router.post("/mfa/disable")
async def disable_mfa(
    token: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Disable MFA for the current user."""
    if not current_user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA not enabled")

    if not verify_totp_token(current_user.mfa_secret, token):
        raise HTTPException(status_code=400, detail="Invalid MFA token")

    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    db.commit()

    return {"message": "MFA disabled successfully"}


@router.get("/oauth/authorize")
async def oauth_authorize(
    client: Optional[str] = None,
    code_challenge: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Redirect to OAuth provider for authorization."""
    app_settings = get_or_create_app_settings(db)
    oauth = get_oauth_config(db)
    if not oauth.enabled or not app_settings.oauth_login_enabled:
        raise HTTPException(status_code=403, detail="OAuth login is disabled")

    if client not in (None, "web", "app") or not PKCE_VALUE_RE.fullmatch(code_challenge or ""):
        raise HTTPException(status_code=400, detail="A valid S256 code challenge is required. Restart sign-in.")

    state = create_oauth_state_token(client, code_challenge)
    redirect_uri = oauth.redirect_uri
    if client == "app" and oauth.app_redirect_uri:
        redirect_uri = quote(oauth.app_redirect_uri, safe="")
    auth_url = (
        f"{oauth.authorize_url}?"
        f"client_id={oauth.client_id}&"
        f"redirect_uri={redirect_uri}&"
        f"response_type=code&"
        f"scope=openid email profile&"
        f"state={state}"
    )
    auth_url += f"&code_challenge={code_challenge}&code_challenge_method=S256"
    return {"auth_url": auth_url}


@router.post("/oauth/callback")
async def oauth_callback(
    code: str = Form(...),
    state: str = Form(...),
    code_verifier: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Handle OAuth callback and create/login user."""
    state_claims = get_oauth_state_claims(state)
    if state_claims is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state. Please try logging in again.")
    expected = state_claims.get("code_challenge")
    if not isinstance(expected, str) or not PKCE_VALUE_RE.fullmatch(expected) or not PKCE_VALUE_RE.fullmatch(code_verifier or ""):
        raise HTTPException(status_code=400, detail="OAuth proof missing or expired. Restart sign-in.")
    actual = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    if not hmac.compare_digest(actual, expected):
        raise HTTPException(status_code=400, detail="OAuth proof does not match. Restart sign-in.")

    app_settings = get_or_create_app_settings(db)
    oauth = get_oauth_config(db)
    if not oauth.enabled or not app_settings.oauth_login_enabled:
        raise HTTPException(status_code=403, detail="OAuth login is disabled")

    redirect_uri = oauth.redirect_uri
    if state_claims.get("client") == "app" and oauth.app_redirect_uri:
        redirect_uri = oauth.app_redirect_uri

    token_request = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": oauth.client_id,
        "client_secret": oauth.client_secret,
    }
    token_request["code_verifier"] = code_verifier

    # Exchange code for token
    async with httpx.AsyncClient() as client:
        token_response = await client.post(oauth.token_url, data=token_request)

        if token_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to obtain access token")

        tokens = token_response.json()
        access_token = tokens.get("access_token")

        # Get user info
        userinfo_response = await client.get(
            oauth.userinfo_url,
            headers={"Authorization": f"Bearer {access_token}"}
        )

        if userinfo_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to get user info")

        userinfo = userinfo_response.json()

    # Bound identities authenticate by the configured provider and stable subject, not email.
    if not isinstance(userinfo, dict):
        raise HTTPException(status_code=400, detail="Invalid identity provider response")
    email = userinfo.get("email")
    oauth_subject = userinfo.get("sub")
    provider_name = app_settings.oauth_provider_name
    if not isinstance(oauth_subject, str) or not oauth_subject or len(oauth_subject) > 255:
        raise HTTPException(status_code=403, detail="Identity provider did not return a valid subject")

    linked = db.query(User).filter(User.oauth_provider == provider_name, User.oauth_subject == oauth_subject).limit(2).all()
    if len(linked) > 1:
        raise HTTPException(status_code=403, detail="Ambiguous linked account. Contact an administrator.")
    user = linked[0] if linked else None
    if user is None:
        if db.query(User).filter(User.oauth_subject == oauth_subject).first():
            raise HTTPException(status_code=403, detail="Account identity does not match. Contact an administrator.")
        if (userinfo.get("email_verified") is not True or not isinstance(email, str)
                or not email.strip() or email != email.strip() or len(email) > 255 or "@" not in email):
            raise HTTPException(status_code=403, detail="A verified email is required for new accounts or account linking.")
        existing = db.query(User).filter(func.lower(User.email) == email.lower()).limit(2).all()
        if existing:
            if (len(existing) != 1 or existing[0].oauth_provider or existing[0].oauth_subject
                    or existing[0].email != email or not settings.OAUTH_ALLOW_VERIFIED_EMAIL_LINKING):
                raise HTTPException(status_code=403, detail="Account identity does not match. Sign in locally or contact an administrator.")
            user = existing[0]
            if not user.is_active:
                raise HTTPException(status_code=403, detail="Account is disabled")
            # Only a deliberate deployment opt-in permits a one-time, verified-email legacy link.
            user.oauth_provider = provider_name
            user.oauth_subject = oauth_subject
        else:
            username = userinfo.get("preferred_username") or email.split("@")[0]
            if not isinstance(username, str) or not username.strip() or len(username) > 100:
                raise HTTPException(status_code=403, detail="Identity provider did not return a valid username")
            if db.query(User).filter(User.username == username).first():
                raise HTTPException(status_code=409, detail="Username is already in use. Contact an administrator.")
            user = User(
                email=email,
                username=username,
                full_name=userinfo.get("name"),
                oauth_provider=provider_name,
                oauth_subject=oauth_subject,
                is_active=True,
                is_admin=should_grant_admin(db, email),
                tour_pending=True,
            )
            db.add(user)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    user.last_login = datetime.utcnow()
    db.commit()
    db.refresh(user)

    from app.services.achievement_service import check_guest_to_member_achievement
    check_guest_to_member_achievement(db, user)

    # Create access token
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    app_access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )

    return {
        "access_token": app_access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "is_admin": user.is_admin
        }
    }


@router.get("/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """Get current user information."""
    needs_location_setup = (
        current_user.timezone is None
        and current_user.country_code is None
        and current_user.preferred_currency is None
    )
    return {
        "id": current_user.id,
        "email": current_user.email,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "birthday": current_user.birthday,
        "is_admin": current_user.is_admin,
        "is_active": current_user.is_active,
        "mfa_enabled": current_user.mfa_enabled,
        "oauth_provider": current_user.oauth_provider,
        "created_at": current_user.created_at,
        "timezone": current_user.timezone,
        "country_code": current_user.country_code,
        "preferred_currency": current_user.preferred_currency,
        "needs_location_setup": needs_location_setup,
        "tour_pending": bool(current_user.tour_pending),
        "notify_birthday_reminders": current_user.notify_birthday_reminders,
        "notify_list_updates_digest": current_user.notify_list_updates_digest,
        "notify_group_added": current_user.notify_group_added,
        "notify_reservation_reminders": current_user.notify_reservation_reminders,
        "avatar_url": current_user.avatar_url,
        "size_top": current_user.size_top,
        "size_bottom": current_user.size_bottom,
        "size_shoe": current_user.size_shoe,
        "gift_preferences": current_user.gift_preferences,
        "preferred_theme": current_user.preferred_theme,
    }
