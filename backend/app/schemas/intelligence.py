"""Location history, search events, associations, change confirmation, and dashboard schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AssociationType, ObservationType, SearchQueryType
from app.schemas.object import BoundingBox, InventoryObjectOut


class LocationObservationOut(BaseModel):
    id: str
    object_id: str
    location_id: str
    location_path: str
    observed_by_user_id: str
    observed_by_name: str
    observation_type: ObservationType
    confidence: float | None = None
    note: str | None = None
    reference_image_url: str | None = None
    observed_at: datetime


class SearchEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    household_id: str
    user_id: str
    query_type: SearchQueryType
    query_text: str | None = None
    result_count: int
    top_object_id: str | None = None
    top_object_name: str | None = None
    created_at: datetime


class ObjectAssociationOut(BaseModel):
    id: str
    source_object_id: str
    source_object_name: str | None = None
    related_object_id: str
    related_object: InventoryObjectOut
    association_type: AssociationType
    strength_score: float = Field(..., ge=0.0, le=1.0)
    co_location_count: int = Field(..., ge=0)
    co_search_count: int = Field(..., ge=0)
    reason: str


class CreateAssociationRequest(BaseModel):
    household_id: str
    source_object_id: str
    related_object_id: str
    association_type: AssociationType = AssociationType.CO_LOCATED
    co_location_increment: int = Field(default=0, ge=0)
    co_search_increment: int = Field(default=0, ge=0)
    reason: str | None = Field(default=None, max_length=512)


class ComparisonItemOut(BaseModel):
    temp_id: str
    change_type: Literal["added", "missing", "possibly_moved", "unchanged"]
    detected_label: str | None = None
    confidence: float | None = None
    bbox: BoundingBox | None = None
    existing_object: InventoryObjectOut | None = None
    suggested_location_id: str | None = None
    suggested_location_path: str | None = None
    note: str


class ComparisonSummary(BaseModel):
    added_count: int = 0
    missing_count: int = 0
    moved_count: int = 0
    unchanged_count: int = 0


class ComparisonReportOut(BaseModel):
    comparison_id: str
    location_id: str
    location_path: str
    previous_image_url: str | None = None
    new_image_url: str
    previous_scan_at: datetime | None = None
    compared_at: datetime
    summary: ComparisonSummary
    items: list[ComparisonItemOut] = Field(default_factory=list)


class ChangeConfirmationAction(BaseModel):
    temp_id: str
    action: Literal[
        "confirm_add",
        "mark_possibly_moved",
        "confirm_moved",
        "keep_present",
        "archive",
        "ignore",
    ]
    object_id: str | None = None
    object_name: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=80)
    new_location_id: str | None = None


class ConfirmChangesRequest(BaseModel):
    comparison_id: str
    location_id: str
    actions: list[ChangeConfirmationAction] = Field(default_factory=list)


class ConfirmChangesResponse(BaseModel):
    updated_count: int
    added_count: int
    history_entries_created: int
    message: str


class DashboardStatsOut(BaseModel):
    active_household_name: str
    total_objects: int
    total_locations: int
    items_needing_verification: int
    recent_objects: list[InventoryObjectOut] = Field(default_factory=list)
    recent_searches: list[SearchEventOut] = Field(default_factory=list)
    verification_queue: list[InventoryObjectOut] = Field(default_factory=list)
