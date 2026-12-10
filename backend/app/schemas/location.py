"""Hierarchical storage location schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import LocationType


class LocationOut(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "a7f14b21-1c98-4b71-90aa-871e4cf98b11",
                "household_id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "parent_id": None,
                "name": "Home",
                "location_type": "home",
                "description": "Primary residence",
                "image_url": None,
                "object_count": 3,
                "full_path": "Home",
                "children": [],
                "created_at": "2026-12-07T10:10:00Z",
                "updated_at": "2026-12-07T10:10:00Z",
            }
        }
    )

    id: str
    household_id: str
    parent_id: str | None = None
    name: str
    location_type: LocationType
    description: str | None = None
    image_url: str | None = None
    object_count: int = 0
    full_path: str
    children: list[LocationOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreateLocationRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "household_id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "parent_id": None,
                "name": "Study Table",
                "location_type": "furniture",
                "description": "Bedroom desk with two drawers",
            }
        }
    )

    household_id: str
    parent_id: str | None = None
    name: str = Field(..., min_length=1, max_length=120)
    location_type: LocationType = LocationType.OTHER
    description: str | None = Field(default=None, max_length=500)


class UpdateLocationRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_id: str | None = None
    location_type: LocationType | None = None
    description: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, max_length=1024)


LocationOut.model_rebuild()
