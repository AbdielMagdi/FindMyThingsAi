"""FindMyThings AI — FastAPI Application Entry Point (Member 2)."""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.database.init_db import init_db
from app.ml.config import get_ml_settings
from app.ml.loader import load_ml_models

OPENAPI_TAGS = [
    {"name": "System", "description": "Health checks and ML service readiness."},
    {"name": "Authentication", "description": "Supabase / local JWT registration, login, logout, and user profile."},
    {"name": "Households", "description": "Shared households, invite codes, and role-based access control."},
    {"name": "Locations", "description": "Hierarchical storage locations (Home → Room → Furniture → Shelf/Drawer)."},
    {"name": "Inventory Objects", "description": "Object CRUD, Supabase Storage image metadata, verification, and moves."},
    {"name": "Dashboard", "description": "Household KPI metrics, recent searches, and verification queue."},
    {"name": "Intelligence & History", "description": "Temporal freshness, location observations, change confirmation, and related object associations."},
    {"name": "AI & Multimodal Search", "description": "Text/OCR/voice search and Member 3 ML integration contracts (YOLO, CLIP, FAISS, EasyOCR, STT)."},
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if os.getenv("TESTING", "").lower() != "true":
        init_db()
        ml_settings = get_ml_settings()
        if ml_settings.ML_AUTO_LOAD:
            load_ml_models(eager_load=False)
    if settings.resolved_storage_mode == "local":
        Path(settings.LOCAL_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Production-style FastAPI backend for **FindMyThings AI** — Intelligent Visual "
            "Household Inventory and Object Retrieval System.\n\n"
            "Provides strict household-level data isolation, RBAC, hierarchical storage trees, "
            "Supabase Storage image metadata, append-only location observation history, search "
            "event logging, evidence-based object associations, and clean ML service contracts."
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    # Serve local uploads only when running in local dev storage mode
    if settings.resolved_storage_mode == "local":
        uploads_dir = Path(settings.LOCAL_STORAGE_DIR)
        uploads_dir.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "health": f"{settings.API_V1_PREFIX}/health",
        }

    return app


app = create_app()
