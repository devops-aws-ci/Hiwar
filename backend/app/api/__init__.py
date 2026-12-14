"""API router aggregation — every sub-router is mounted under /api."""
from fastapi import APIRouter

from app.api import auth, channels, imports, messages, realtime, workspaces

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(workspaces.router, prefix="/workspaces", tags=["workspaces"])
api_router.include_router(channels.router, prefix="/channels", tags=["channels"])
api_router.include_router(messages.router, prefix="/messages", tags=["messages"])
api_router.include_router(imports.router, prefix="/workspaces", tags=["imports"])
api_router.include_router(realtime.router, tags=["realtime"])
