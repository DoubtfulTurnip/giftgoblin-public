import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings
from app.core.limiter import limiter
from app.version import __version__
from app.api import wishlist_transfer
from app.api import background_jobs
from app.api import auth, users, items, lists, achievements, admin, groups, guest, bugs, secret_santa, notifications, santa_public, events


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        if request.url.path.startswith("/api/santa/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=()"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "connect-src 'self'; "
            "font-src 'self' data:; "
            "frame-ancestors 'none';"
        )
        return response

app = FastAPI(
    title="GiftGoblin API",
    description="A self-hosted gift registry and wish list application",
    version=__version__,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.get("/api/version", tags=["System"])
async def get_version():
    """Return the running build version and git SHA. No auth required."""
    return JSONResponse({
        "version": __version__,
        "sha": os.environ.get("BUILD_SHA", "unknown"),
    })


# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(items.router, prefix="/api/items", tags=["Items"])
app.include_router(wishlist_transfer.router, prefix="/api/lists", tags=["Lists"])
app.include_router(lists.router, prefix="/api/lists", tags=["Lists"])
app.include_router(achievements.router, prefix="/api/achievements", tags=["Achievements"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(background_jobs.router, prefix="/api/admin", tags=["Admin"])
app.include_router(groups.router, prefix="/api/groups", tags=["Groups"])
app.include_router(guest.router, prefix="/api", tags=["Guest"])
app.include_router(bugs.router, prefix="/api", tags=["Bugs"])
app.include_router(notifications.router, prefix="/api", tags=["Notifications"])
app.include_router(secret_santa.router, prefix="/api/groups", tags=["Secret Santa"])
app.include_router(santa_public.router, prefix="/api/santa", tags=["Secret Santa (public)"])
app.include_router(events.router, prefix="/api/events", tags=["Events"])


@app.get("/health")
async def health_check():
    """Health check endpoint for Docker healthcheck."""
    return {"status": "healthy"}


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Welcome to GiftGoblin API",
        "version": "1.0.0",
        "docs": "/docs",
    }
