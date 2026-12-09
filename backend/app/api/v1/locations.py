"""Hierarchical storage location REST endpoints."""
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.location import CreateLocationRequest, LocationOut, UpdateLocationRequest
from app.services.location_service import LocationService

router = APIRouter(prefix="/locations", tags=["Locations"])


@router.get(
    "/hierarchy",
    response_model=list[LocationOut],
    summary="Retrieve the nested hierarchical storage tree for a household",
)
def get_location_hierarchy(
    household_id: str = Query(..., description="Household UUID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LocationOut]:
    return LocationService(db).get_hierarchy(current_user, household_id)


@router.get(
    "",
    response_model=list[LocationOut],
    summary="List all storage locations for a household as a flat list",
)
def list_locations(
    household_id: str = Query(..., description="Household UUID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LocationOut]:
    return LocationService(db).list_flat(current_user, household_id)


@router.post(
    "",
    response_model=LocationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a storage location (optional parent_id for nesting)",
)
def create_location(
    payload: CreateLocationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationOut:
    return LocationService(db).create_location(current_user, payload)


@router.get(
    "/{location_id}",
    response_model=LocationOut,
    summary="Get a single storage location by ID",
)
def get_location(
    location_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationOut:
    return LocationService(db).get_location(current_user, location_id)


@router.put(
    "/{location_id}",
    response_model=LocationOut,
    summary="Update a storage location's name, type, description, or parent",
)
def update_location(
    location_id: str,
    payload: UpdateLocationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LocationOut:
    return LocationService(db).update_location(current_user, location_id, payload)


@router.delete(
    "/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an empty storage location (admin/owner)",
)
def delete_location(
    location_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    LocationService(db).delete_location(current_user, location_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
