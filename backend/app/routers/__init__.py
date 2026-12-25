"""
Router package initialization
"""
from fastapi import APIRouter

# Placeholder routers - to be implemented
auth = APIRouter()
users = APIRouter()
items = APIRouter()
lists = APIRouter()
achievements = APIRouter()
admin = APIRouter()


@auth.get("/health")
async def auth_health():
    return {"status": "ok", "router": "auth"}


@users.get("/health")
async def users_health():
    return {"status": "ok", "router": "users"}


@items.get("/health")
async def items_health():
    return {"status": "ok", "router": "items"}


@lists.get("/health")
async def lists_health():
    return {"status": "ok", "router": "lists"}


@achievements.get("/health")
async def achievements_health():
    return {"status": "ok", "router": "achievements"}


@admin.get("/health")
async def admin_health():
    return {"status": "ok", "router": "admin"}
