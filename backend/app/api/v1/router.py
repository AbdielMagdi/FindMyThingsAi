"""Aggregated API v1 router."""
from fastapi import APIRouter

from app.api.v1 import ai, auth, dashboard, health, households, intelligence, locations, objects

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(households.router)
api_router.include_router(locations.router)
api_router.include_router(objects.router)
api_router.include_router(dashboard.router)
api_router.include_router(intelligence.router)
api_router.include_router(ai.router)
