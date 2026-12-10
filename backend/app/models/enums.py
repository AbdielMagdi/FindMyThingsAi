"""Domain enumerations shared across ORM models, Pydantic schemas, and services."""
from enum import Enum


class HouseholdRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


ROLE_RANK: dict[HouseholdRole, int] = {
    HouseholdRole.VIEWER: 1,
    HouseholdRole.MEMBER: 2,
    HouseholdRole.ADMIN: 3,
    HouseholdRole.OWNER: 4,
}


class LocationType(str, Enum):
    HOME = "home"
    ROOM = "room"
    FURNITURE = "furniture"
    SHELF = "shelf"
    DRAWER = "drawer"
    BOX = "box"
    OTHER = "other"


class FreshnessStatus(str, Enum):
    RECENTLY_VERIFIED = "recently_verified"
    NEEDS_VERIFICATION = "needs_verification"
    POSSIBLY_MOVED = "possibly_moved"
    OUTDATED = "outdated"


class ObservationType(str, Enum):
    REGISTERED = "registered"
    CONFIRMED = "confirmed"
    REDETECTED = "redetected"
    MOVED = "moved"
    MISSING_IN_SCAN = "missing_in_scan"
    MANUAL_UPDATE = "manual_update"


class SearchQueryType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VOICE = "voice"
    OCR = "ocr"


class ImageSourceType(str, Enum):
    CAMERA = "camera"
    GALLERY = "gallery"
    CROP = "crop"
    DOCUMENT = "document"


class AssociationType(str, Enum):
    CO_LOCATED = "co_located"
    CO_SEARCHED = "co_searched"
    BOTH = "both"
