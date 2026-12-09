"""Household management and RBAC membership REST endpoints."""
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.household import (
    CreateHouseholdRequest,
    HouseholdMemberOut,
    HouseholdOut,
    InviteMemberRequest,
    JoinHouseholdRequest,
    UpdateMemberRoleRequest,
)
from app.services.household_service import HouseholdService

router = APIRouter(prefix="/households", tags=["Households"])


@router.get(
    "",
    response_model=list[HouseholdOut],
    summary="List households the authenticated user belongs to",
)
def list_households(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HouseholdOut]:
    return HouseholdService(db).list_households(current_user)


@router.post(
    "",
    response_model=HouseholdOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new household (creator becomes owner)",
)
def create_household(
    payload: CreateHouseholdRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    return HouseholdService(db).create_household(current_user, payload)


@router.post(
    "/join",
    response_model=HouseholdOut,
    summary="Join an existing household using its invite code",
)
def join_household_by_code(
    payload: JoinHouseholdRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    return HouseholdService(db).join_by_code(current_user, payload)


@router.get(
    "/{household_id}",
    response_model=HouseholdOut,
    summary="Get household details (requires membership)",
)
def get_household(
    household_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    return HouseholdService(db).get_household(current_user, household_id)


@router.get(
    "/{household_id}/members",
    response_model=list[HouseholdMemberOut],
    summary="List all members of a household",
)
def list_household_members(
    household_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HouseholdMemberOut]:
    return HouseholdService(db).list_members(current_user, household_id)


@router.post(
    "/{household_id}/members",
    response_model=HouseholdMemberOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add/invite a registered user to the household (admin/owner)",
)
def invite_household_member(
    household_id: str,
    payload: InviteMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HouseholdMemberOut:
    return HouseholdService(db).invite_member(current_user, household_id, payload)


@router.patch(
    "/{household_id}/members/{member_id}",
    response_model=HouseholdMemberOut,
    summary="Update a household member's role (RBAC protected)",
)
def update_household_member_role(
    household_id: str,
    member_id: str,
    payload: UpdateMemberRoleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HouseholdMemberOut:
    return HouseholdService(db).update_member_role(current_user, household_id, member_id, payload)


@router.delete(
    "/{household_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a household member or leave the household",
)
def remove_household_member(
    household_id: str,
    member_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    HouseholdService(db).remove_member(current_user, household_id, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
