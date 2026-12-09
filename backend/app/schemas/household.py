"""Household and RBAC membership schemas."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import HouseholdRole
from app.schemas.auth import UserOut


class HouseholdOut(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "name": "Rivera Apartment",
                "description": "Main 2BHK shared inventory",
                "invite_code": "FMT-7K2P-9X4Q",
                "created_by": "550e8400-e29b-41d4-a716-446655440000",
                "member_count": 2,
                "object_count": 14,
                "created_at": "2026-12-07T10:05:00Z",
            }
        }
    )

    id: str
    name: str
    description: str | None = None
    invite_code: str
    created_by: str
    member_count: int
    object_count: int
    created_at: datetime


class HouseholdMemberOut(BaseModel):
    id: str
    household_id: str
    user_id: str
    role: HouseholdRole
    user: UserOut
    joined_at: datetime


class CreateHouseholdRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Rivera Apartment",
                "description": "Shared family apartment inventory",
            }
        }
    )

    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class InviteMemberRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "maya@example.com",
                "role": "member",
            }
        }
    )

    email: EmailStr
    role: HouseholdRole = HouseholdRole.MEMBER


class UpdateMemberRoleRequest(BaseModel):
    role: HouseholdRole


class JoinHouseholdRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"invite_code": "FMT-7K2P-9X4Q"}})

    invite_code: str = Field(..., min_length=4, max_length=32)
