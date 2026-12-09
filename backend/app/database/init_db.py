"""Database initialization helper."""
from app.database.base import Base
from app.database.session import engine
import app.models  # noqa: F401


def init_db() -> None:
    """Create all tables directly (convenience helper alongside Alembic migrations)."""
    Base.metadata.create_all(bind=engine)
