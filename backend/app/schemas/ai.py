"""Shared AI, Search, OCR, and Health Check schemas (Frontend + ML team contract)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SearchQueryType
from app.schemas.intelligence import ObjectAssociationOut
from app.schemas.object import BoundingBox, InventoryObjectOut


class OCRResultOut(BaseModel):
    extracted_text: str
    redacted_sensitive_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    document_type: Literal["bill", "warranty", "label", "receipt", "other"] = "other"


class DetectedObjectCandidateOut(BaseModel):
    detection_id: str
    label: str
    category: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox
    cropped_image_url: str | None = None


class DetectionResponseOut(BaseModel):
    image_id: str
    uploaded_image_url: str
    image_width: int
    image_height: int
    model_name: str
    inference_time_ms: float
    detections: list[DetectedObjectCandidateOut] = Field(default_factory=list)
    ocr_preview: OCRResultOut | None = None


class TextSearchRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "household_id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "query": "Where is my black charger?",
                "documents_only": False,
            }
        }
    )

    household_id: str
    query: str = Field(..., min_length=1, max_length=500)
    documents_only: bool = False


class SearchResultItemOut(BaseModel):
    object: InventoryObjectOut
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    match_type: Literal["keyword", "semantic", "visual", "ocr", "hybrid"]
    matched_snippet: str | None = None


class SearchResponseOut(BaseModel):
    query_type: SearchQueryType
    query_text: str
    transcribed_text: str | None = None
    total_results: int
    search_event_id: str
    results: list[SearchResultItemOut] = Field(default_factory=list)
    recommendations: list[ObjectAssociationOut] = Field(default_factory=list)


class TextEmbeddingRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class EmbeddingResponseOut(BaseModel):
    model_name: str
    dimensions: int
    embedding: list[float]


class ModelsLoadedStatus(BaseModel):
    yolo: bool = False
    clip: bool = False
    sentence_transformers: bool = False
    faiss: bool = False
    easyocr: bool = False
    stt: bool = False


class HealthCheckResponseOut(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    version: str
    auth_mode: str | None = None
    storage_mode: str | None = None
    database_dialect: str | None = None
    models_loaded: ModelsLoadedStatus
    message: str | None = None
