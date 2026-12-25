from datetime import datetime, timedelta
import secrets
from typing import Optional
from authlib.jose import JsonWebToken
from authlib.jose.errors import JoseError
from passlib.context import CryptContext
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
import pyotp

# Use pbkdf2_sha256 for new hashes to avoid runtime issues with the bcrypt
# backend in some container environments, while retaining compatibility with
# existing bcrypt-based hashes.
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256", "bcrypt_sha256", "bcrypt"],
    deprecated="auto",
)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")

# Restrict to the configured algorithm only, to avoid JWT algorithm-confusion attacks.
jwt = JsonWebToken(algorithms=[settings.ALGORITHM])


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password."""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode({"alg": settings.ALGORITHM}, to_encode, settings.SECRET_KEY)
    return encoded_jwt.decode("utf-8")


def decode_access_token(token: str) -> Optional[dict]:
    """Decode a JWT access token."""
    try:
        claims = jwt.decode(token, settings.SECRET_KEY)
        claims.validate()
        return dict(claims)
    except JoseError:
        return None


def _access_user_id(token: str) -> Optional[int]:
    """Accept only issued user access tokens, never MFA challenges or OAuth states."""
    payload = decode_access_token(token)
    subject = payload.get("sub") if payload else None
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal() or len(subject) > 10:
        return None
    user_id = int(subject)
    return user_id if 0 < user_id <= 2_147_483_647 else None


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Get the current authenticated user."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    user_id = _access_user_id(token)
    if user_id is None:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if user is None:
        raise credentials_exception

    return user


async def get_optional_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """Returns the current user if authenticated, None otherwise. Does not raise 401."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    user_id = _access_user_id(authorization.removeprefix("Bearer "))
    if user_id is None:
        return None
    return db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()


async def get_current_active_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get the current authenticated admin user."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions"
        )
    return current_user


def create_mfa_challenge_token(user_id: int) -> str:
    """Create a short-lived token used only for MFA verification (5 minutes)."""
    expire = datetime.utcnow() + timedelta(minutes=5)
    payload = {"sub": f"mfa:{user_id}", "exp": expire}
    encoded_jwt = jwt.encode({"alg": settings.ALGORITHM}, payload, settings.SECRET_KEY)
    return encoded_jwt.decode("utf-8")


def verify_mfa_challenge_token(token: str) -> Optional[int]:
    """Decode a MFA challenge token and return the user_id, or None if invalid."""
    try:
        claims = jwt.decode(token, settings.SECRET_KEY)
        claims.validate()
        sub: str = claims.get("sub", "")
        if not sub.startswith("mfa:"):
            return None
        return int(sub[4:])
    except (JoseError, ValueError):
        return None


def create_oauth_state_token(client: Optional[str] = None, code_challenge: Optional[str] = None) -> str:
    """Create a short-lived signed state token for OAuth CSRF protection (10 minutes)."""
    expire = datetime.utcnow() + timedelta(minutes=10)
    payload = {"sub": "oauth_state", "exp": expire, "jti": secrets.token_urlsafe(24)}
    if code_challenge:
        payload["code_challenge"] = code_challenge
    if client == "app":
        payload["client"] = "app"
    encoded_jwt = jwt.encode({"alg": settings.ALGORITHM}, payload, settings.SECRET_KEY)
    return encoded_jwt.decode("utf-8")


def get_oauth_state_claims(token: str) -> Optional[dict]:
    """Return the claims of a valid, unexpired OAuth state token, else None."""
    try:
        claims = jwt.decode(token, settings.SECRET_KEY)
        claims.validate()
    except JoseError:
        return None
    if claims.get("sub") != "oauth_state":
        return None
    return dict(claims)


def verify_oauth_state_token(token: str) -> bool:
    """Verify that a state token is valid and unexpired."""
    return get_oauth_state_claims(token) is not None


def generate_totp_secret() -> str:
    """Generate a new TOTP secret."""
    return pyotp.random_base32()


def verify_totp_token(secret: str, token: str) -> bool:
    """Verify a TOTP token."""
    totp = pyotp.TOTP(secret)
    return totp.verify(token, valid_window=1)


def get_totp_uri(secret: str, email: str) -> str:
    """Get the TOTP provisioning URI for QR code generation."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name="GiftGoblin")
