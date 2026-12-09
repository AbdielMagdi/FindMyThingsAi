"""Inventory object, image metadata, and freshness schemas."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import FreshnessStatus, ImageSourceType


class BoundingBox(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    width: float = Field(..., ge=0.0, le=1.0)
    height: float = Field(..., ge=0.0, le=1.0)


class ObjectImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    object_id: str
    storage_path: str
    image_url: str
    thumbnail_url: str | None = None
    is_primary: bool = False
    bbox: BoundingBox | None = None
    source_type: ImageSourceType = ImageSourceType.CAMERA
    captured_at: datetime


class FreshnessFactors(BaseModel):
    days_since_verification: int = Field(..., ge=0)
    newer_location_image_exists: bool = False
    redetected_in_latest_scan: bool = False
    reported_moved_by: str | None = None


class FreshnessReport(BaseModel):
    object_id: str
    score: int = Field(..., ge=0, le=100)
    status: FreshnessStatus
    label: str
    disclaimer: str
    factors: FreshnessFactors
    last_verified_at: datetime


class InventoryObjectOut(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "b62d8f0f-4f9e-4c4b-bc64-1e8b3df31234",
                "household_id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "location_id": "a7f14b21-1c98-4b71-90aa-871e4cf98b11",
                "location_path": "Home > Bedroom > Study Table > Drawer 1",
                "name": "USB-C Laptop Charger",
                "category": "Chargers & Cables",
                "description": "65W GaN fast charger",
                "color": "Black",
                "brand": "Anker",
                "tags": ["usb-c", "charger", "laptop"],
                "quantity": 1,
                "is_archived": False,
                "is_document": False,
                "ocr_extracted_text": None,
                "ocr_redacted": False,
                "primary_image_url": "https://example.supabase.co/storage/v1/object/public/findmythings-images/...",
                "images": [],
                "freshness": {
                    "object_id": "b62d8f0f-4f9e-4c4b-bc64-1e8b3df31234",
                    "score": 96,
                    "status": "recently_verified",
                    "label": "Recently Verified",
                    "disclaimer": "Last recorded location only — physical presence cannot be guaranteed without a fresh check.",
                    "factors": {
                        "days_since_verification": 0,
                        "newer_location_image_exists": False,
                        "redetected_in_latest_scan": False,
                        "reported_moved_by": None,
                    },
                    "last_verified_at": "2026-12-07T10:15:00Z",
                },
                "last_verified_at": "2026-12-07T10:15:00Z",
                "created_by": "550e8400-e29b-41d4-a716-446655440000",
                "created_at": "2026-12-07T10:15:00Z",
                "updated_at": "2026-12-07T10:15:00Z",
            }
        }
    )

    id: str
    household_id: str
    location_id: str
    location_path: str
    name: str
    category: str
    description: str | None = None
    color: str | None = None
    brand: str | None = None
    tags: list[str] = Field(default_factory=list)
    quantity: int = 1
    is_archived: bool = False
    is_document: bool = False
    ocr_extracted_text: str | None = None
    ocr_redacted: bool = False
    primary_image_url: str | None = None
    images: list[ObjectImageOut] = Field(default_factory=list)
    freshness: FreshnessReport
    last_verified_at: datetime
    created_by: str
    created_at: datetime
    updated_at: datetime


class RegisterObjectRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "household_id": "8e1c8e7c-414b-4b27-a1e2-1d6b9c8f4321",
                "location_id": "a7f14b21-1c98-4b71-90aa-871e4cf98b11",
                "name": "USB-C Laptop Charger",
                "category": "Chargers & Cables",
                "description": "65W GaN adapter",
                "color": "Black",
                "brand": "Anker",
                "tags": ["usb-c", "charger"],
                "quantity": 1,
                "is_document": False,
                "store_ocr_text": False,
            }
        }
    )

    household_id: str
    location_id: str
    name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(default="Other", min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, max_length=60)
    brand: str | None = Field(default=None, max_length=100)
    tags: list[str] = Field(default_factory=list)
    quantity: int = Field(default=1, ge=1, le=9999)
    image_uri: str | None = None
    image_url: str | None = Field(default=None, max_length=1024)
    bbox: BoundingBox | None = None
    is_document: bool = False
    ocr_extracted_text: str | None = None
    store_ocr_text: bool = False
    detection_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class UpdateObjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    location_id: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, max_length=60)
    brand: str | None = Field(default=None, max_length=100)
    tags: list[str] | None = None
    quantity: int | None = Field(default=None, ge=1, le=9999)
    is_archived: bool | None = None


class VerifyObjectLocationRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    location_id: str | None = None
    reference_image_url: str | None = Field(default=None, max_length=1024)


class ReportObjectMovedRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    new_location_id: str | None = None
    reference_image_url: str | None = Field(default=None, max_length=1024)
