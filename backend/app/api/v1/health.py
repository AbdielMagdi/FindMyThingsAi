"""System health and model availability endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.ml.intelligence_bridge import is_member4_available
from app.ml.registry import ml_registry
from app.schemas.ai import HealthCheckResponseOut

router = APIRouter(tags=["System"])


@router.get(
    "/health",
    response_model=HealthCheckResponseOut,
    summary="Check backend, database, storage, and ML model readiness",
)
def health_check(db: Session = Depends(get_db)) -> HealthCheckResponseOut:
    settings = get_settings()
    db_ok = True
    dialect = "unknown"
    try:
        db.execute(text("SELECT 1"))
        if db.bind is not None:
            dialect = db.bind.dialect.name
    except Exception:
        db_ok = False

    models = ml_registry.status()
    model_flags = models.model_dump()
    all_ml_loaded = all(model_flags.values())
    any_ml_loaded = any(model_flags.values())
    m4_note = " Member 4 Intelligence module attached." if is_member4_available() else ""
    if not db_ok:
        status_val = "unavailable"
        msg = "Database connectivity check failed."
    elif all_ml_loaded:
        status_val = "ok"
        msg = f"All backend, database, ML, and STT services are operational.{m4_note}"
    elif any_ml_loaded:
        loaded_names = [name for name, flag in model_flags.items() if flag]
        status_val = "ok"
        msg = (
            "Core backend and ML modules operational "
            f"({', '.join(loaded_names)} loaded).{m4_note}"
        )
    else:
        status_val = "ok"
        msg = (
            "Core backend, database, auth, storage, and keyword/OCR search are operational."
            f"{m4_note} Optional CV/vector models are not yet attached."
        )

    return HealthCheckResponseOut(
        status=status_val,  # type: ignore[arg-type]
        version=settings.APP_VERSION,
        auth_mode=settings.resolved_auth_mode,
        storage_mode=settings.resolved_storage_mode,
        database_dialect=dialect,
        models_loaded=models,
        message=msg,
    )
