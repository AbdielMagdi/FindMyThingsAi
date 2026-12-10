"""Dashboard aggregation endpoint."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.intelligence import DashboardStatsOut
from app.services.intelligence_service import IntelligenceService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "",
    response_model=DashboardStatsOut,
    summary="Get household KPI summary, recent objects, recent searches, and verification queue",
)
def get_dashboard(
    household_id: str = Query(..., description="Household UUID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsOut:
    return IntelligenceService(db).get_dashboard(current_user, household_id)
