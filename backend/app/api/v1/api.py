"""
Main API router - aggregates all endpoint routers
"""

from fastapi import APIRouter

# from app.api.v1.endpoints import auth, users, wishlists, items, purchases, achievements, admin

api_router = APIRouter()

# Health check
@api_router.get("/health")
async def health_check():
    """API health check"""
    return {"status": "healthy", "service": "giftgoblin-api"}

# Include endpoint routers (will be uncommented as we build them)
# api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
# api_router.include_router(users.router, prefix="/users", tags=["Users"])
# api_router.include_router(wishlists.router, prefix="/wishlists", tags=["Wishlists"])
# api_router.include_router(items.router, prefix="/items", tags=["Items"])
# api_router.include_router(purchases.router, prefix="/purchases", tags=["Purchases"])
# api_router.include_router(achievements.router, prefix="/achievements", tags=["Achievements"])
# api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
