"""Shared Pydantic schemas for FindMyThings AI Member 4 Intelligence Module.

All schemas are aligned with the Member 1 (Mobile), Member 2 (FastAPI Backend),
and Member 3 (YOLO/CLIP/FAISS) JSON contracts so adapters require zero core rewrites.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class FreshnessStatus(str, Enum):
    RECENTLY_VERIFIED = "recently_verified"
    NEEDS_VERIFICATION = "needs_verification"
    POSSIBLY_MOVED = "possibly_moved"
    OUTDATED = "outdated"


class ConfirmationStatus(str, Enum):
    CONFIRMED = "confirmed"
    UNCONFIRMED = "unconfirmed"
    DISPUTED = "disputed"
    PENDING = "pending"


class ObservationType(str, Enum):
    REGISTERED = "registered"
    CONFIRMED = "confirmed"
    REDETECTED = "redetected"
    MOVED = "moved"
    MISSING_IN_SCAN = "missing_in_scan"
    MANUAL_UPDATE = "manual_update"


class AssociationType(str, Enum):
    CO_LOCATED = "co_located"
    CO_SEARCHED = "co_searched"
    HISTORICALLY_CO_LOCATED = "historically_co_located"
    BOTH = "both"


class BoundingBox(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    width: float = Field(..., ge=0.0, le=1.0)
    height: float = Field(..., ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# Task 1: Location Freshness Intelligence
# ---------------------------------------------------------------------------


class FreshnessInput(BaseModel):
    """Inputs required to calculate temporal location freshness for an object."""

    object_id: str
    last_confirmed_at: datetime
    latest_observation_at: datetime | None = None
    newer_location_image_exists: bool = False
    redetected_in_newer_photo: bool = False
    missing_in_latest_scan: bool = False
    user_reported_moved: bool = False
    reported_moved_by: str | None = None


class FreshnessFactors(BaseModel):
    days_since_verification: int = Field(..., ge=0)
    hours_since_verification: float = Field(..., ge=0.0)
    latest_observation_at: datetime | None = None
    newer_location_image_exists: bool = False
    redetected_in_latest_scan: bool = False
    missing_in_latest_scan: bool = False
    user_reported_moved: bool = False
    reported_moved_by: str | None = None
    score_breakdown: dict[str, int] = Field(default_factory=dict)


class FreshnessReport(BaseModel):
    object_id: str
    score: int = Field(..., ge=0, le=100)
    status: FreshnessStatus
    label: str
    disclaimer: str
    last_verified_at: datetime
    last_verified_date: str
    factors: FreshnessFactors


# ---------------------------------------------------------------------------
# Task 2: Location History
# ---------------------------------------------------------------------------


class LocationObservationRecord(BaseModel):
    id: str
    object_id: str
    object_name: str | None = None
    household_id: str = "default-household"
    location_id: str
    location_path: str
    observation_type: ObservationType = ObservationType.CONFIRMED
    confirmation_status: ConfirmationStatus = ConfirmationStatus.CONFIRMED
    observed_by_user_id: str = "system"
    observed_by_name: str = "System"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    note: str | None = None
    reference_image_url: str | None = None
    observed_at: datetime


class LocationHistorySummary(BaseModel):
    object_id: str
    object_name: str | None = None
    total_observations: int
    current_confirmed_location_id: str | None = None
    current_confirmed_location_path: str | None = None
    last_verified_at: datetime | None = None
    distinct_locations_visited: list[str] = Field(default_factory=list)
    observations: list[LocationObservationRecord] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Task 3: Inventory Change Detection & Reconciliation
# ---------------------------------------------------------------------------


class InventoryItemSnapshot(BaseModel):
    """Representation of a registered object for comparison & recommendation workflows."""

    object_id: str
    household_id: str = "default-household"
    name: str
    category: str = "Other"
    location_id: str
    location_path: str
    tags: list[str] = Field(default_factory=list)
    bbox: BoundingBox | None = None
    embedding: list[float] | None = None
    is_archived: bool = False
    last_verified_at: datetime | None = None
    primary_image_url: str | None = None


class DetectedItemInput(BaseModel):
    """Normalized detection produced by YOLO (Member 3) or mock JSON."""

    detection_id: str
    label: str
    category: str = "Other"
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox | None = None
    embedding: list[float] | None = None
    cropped_image_url: str | None = None


class ComparisonChangeItem(BaseModel):
    temp_id: str
    change_type: Literal["added", "missing", "possibly_moved", "unchanged"]
    detected_label: str | None = None
    detected_category: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    match_score: float | None = Field(default=None, ge=0.0, le=1.0)
    bbox: BoundingBox | None = None
    existing_object_id: str | None = None
    existing_object_name: str | None = None
    previous_location_id: str | None = None
    previous_location_path: str | None = None
    suggested_location_id: str | None = None
    suggested_location_path: str | None = None
    requires_user_confirmation: bool = True
    recommended_actions: list[str] = Field(default_factory=list)
    note: str


class ComparisonSummary(BaseModel):
    added_count: int = 0
    missing_count: int = 0
    moved_count: int = 0
    unchanged_count: int = 0


class ComparisonReport(BaseModel):
    comparison_id: str
    household_id: str
    location_id: str
    location_path: str
    previous_image_url: str | None = None
    new_image_url: str | None = None
    previous_scan_at: datetime | None = None
    compared_at: datetime
    auto_applied: bool = False
    confirmation_notice: str = (
        "No inventory items were automatically added, moved, or deleted. "
        "Please review and explicitly confirm each proposed change."
    )
    summary: ComparisonSummary
    items: list[ComparisonChangeItem] = Field(default_factory=list)


class UserChangeDecision(BaseModel):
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
    object_name: str | None = None
    category: str | None = None
    new_location_id: str | None = None
    new_location_path: str | None = None
    note: str | None = None


class ReconciliationRequest(BaseModel):
    comparison_id: str
    household_id: str
    location_id: str
    location_path: str
    confirmed_by_user_id: str = "user-1"
    confirmed_by_name: str = "Household Member"
    decisions: list[UserChangeDecision] = Field(default_factory=list)


class ReconciliationResult(BaseModel):
    comparison_id: str
    added_count: int = 0
    updated_count: int = 0
    moved_count: int = 0
    archived_count: int = 0
    ignored_count: int = 0
    history_entries_created: int = 0
    created_object_ids: list[str] = Field(default_factory=list)
    observations_created: list[LocationObservationRecord] = Field(default_factory=list)
    message: str


# ---------------------------------------------------------------------------
# Task 4: Related Object Recommendations
# ---------------------------------------------------------------------------


class SearchEventRecord(BaseModel):
    id: str
    household_id: str
    user_id: str
    query_type: Literal["text", "image", "voice"] = "text"
    query_text: str
    matched_object_ids: list[str] = Field(default_factory=list)
    top_object_id: str | None = None
    created_at: datetime


class RecommendationEvidence(BaseModel):
    current_co_location_count: int = Field(default=0, ge=0)
    historical_co_location_count: int = Field(default=0, ge=0)
    co_search_count: int = Field(default=0, ge=0)
    shared_locations: list[str] = Field(default_factory=list)


class ObjectRecommendation(BaseModel):
    source_object_id: str
    source_object_name: str
    related_object_id: str
    related_object_name: str
    related_object_category: str
    related_object_location_path: str
    association_type: AssociationType
    strength_score: float = Field(..., ge=0.0, le=1.0)
    evidence: RecommendationEvidence
    reason: str


# ---------------------------------------------------------------------------
# Task 5: Voice Search
# ---------------------------------------------------------------------------


class VoiceTranscriptionResult(BaseModel):
    raw_transcript: str
    normalized_query: str
    extracted_keywords: list[str] = Field(default_factory=list)
    intent: Literal["locate_object", "find_document", "list_location", "general_search"] = (
        "locate_object"
    )
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    provider_name: str
    language: str = "en"
    duration_ms: float = 0.0


class SemanticSearchPayload(BaseModel):
    """Prepared payload sent to Member 3's semantic search service."""

    household_id: str
    query_type: Literal["voice"] = "voice"
    raw_transcript: str
    semantic_query: str
    keywords: list[str] = Field(default_factory=list)
    documents_only: bool = False
    top_k: int = 10


class VoiceSearchResultItem(BaseModel):
    object_id: str
    name: str
    category: str
    location_path: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    match_type: Literal["keyword", "semantic", "visual", "ocr", "hybrid"] = "semantic"
    last_verified_at: datetime | None = None
    freshness: FreshnessReport | None = None


class VoiceSearchResponse(BaseModel):
    transcription: VoiceTranscriptionResult
    search_payload: SemanticSearchPayload
    total_results: int
    results: list[VoiceSearchResultItem] = Field(default_factory=list)
    recommendations: list[ObjectRecommendation] = Field(default_factory=list)
