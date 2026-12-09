"""Intelligence REST endpoints: freshness, history, comparison, confirmations, recommendations, search logs."""
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access, get_current_user
from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.database.session import get_db
from app.ml.registry import ml_registry
from app.models.enums import HouseholdRole
from app.models.user import User
from app.repositories.location_repo import LocationRepository
from app.schemas.intelligence import (
    ComparisonReportOut,
    ConfirmChangesRequest,
    ConfirmChangesResponse,
    CreateAssociationRequest,
    LocationObservationOut,
    ObjectAssociationOut,
    SearchEventOut,
)
from app.schemas.object import FreshnessReport
from app.services.intelligence_service import IntelligenceService
from app.services.search_service import SearchService

router = APIRouter(tags=["Intelligence & History"])


@router.get(
    "/intelligence/freshness/{object_id}",
    response_model=FreshnessReport,
    summary="Compute temporal location freshness report for an object",
)
def get_freshness_report(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FreshnessReport:
    return IntelligenceService(db).get_freshness_report(current_user, object_id)


@router.get(
    "/intelligence/history/{object_id}",
    response_model=list[LocationObservationOut],
    summary="Retrieve chronological location observation history for an object",
)
def get_location_history(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LocationObservationOut]:
    return IntelligenceService(db).get_location_history(current_user, object_id)


@router.post(
    "/intelligence/compare",
    response_model=ComparisonReportOut,
    summary="Compare a new storage-area image against prior observations (requires Member 3 YOLO module)",
)
async def compare_storage_image(
    household_id: str = Form(...),
    location_id: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComparisonReportOut:
    ensure_household_access(db, household_id, current_user, HouseholdRole.MEMBER)
    loc = LocationRepository(db).get_in_household(household_id, location_id)
    if loc is None:
        raise NotFoundError("Storage location not found in this household.")

    _ = await file.read()
    if ml_registry.detector is None:
        raise ServiceUnavailableError(
            "Visual inventory comparison requires the YOLO object detection module (Member 3), "
            "which is not loaded on this server. No fabricated comparison report was generated."
        )
    raise ServiceUnavailableError(
        "Comparison pipeline hook is registered for Member 3 detector integration."
    )


@router.post(
    "/intelligence/confirm-changes",
    response_model=ConfirmChangesResponse,
    summary="Apply human-confirmed inventory additions, moves, verifications, or archives",
)
def confirm_inventory_changes(
    payload: ConfirmChangesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConfirmChangesResponse:
    return IntelligenceService(db).confirm_changes(current_user, payload)


@router.get(
    "/intelligence/recommendations/{object_id}",
    response_model=list[ObjectAssociationOut],
    summary="Get evidence-based related object recommendations for a specific object",
)
def get_recommendations_for_object(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ObjectAssociationOut]:
    return IntelligenceService(db).get_recommendations_for_object(current_user, object_id)


@router.get(
    "/intelligence/recommendations",
    response_model=list[ObjectAssociationOut],
    summary="Get top evidence-based object associations across a household",
)
def get_household_recommendations(
    household_id: str = Query(..., description="Household UUID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ObjectAssociationOut]:
    return IntelligenceService(db).get_household_recommendations(current_user, household_id)


@router.post(
    "/intelligence/associations",
    response_model=ObjectAssociationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record co-location or co-search evidence between two household objects",
)
def create_or_update_association(
    payload: CreateAssociationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ObjectAssociationOut:
    return IntelligenceService(db).create_or_update_association(current_user, payload)


@router.get(
    "/search/events",
    response_model=list[SearchEventOut],
    summary="List recent logged search events for a household",
)
def list_search_events(
    household_id: str = Query(..., description="Household UUID"),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SearchEventOut]:
    return SearchService(db).list_search_events(current_user, household_id, limit=limit)
