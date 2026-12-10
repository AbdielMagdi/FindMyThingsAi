"""Temporal location freshness calculation and InventoryObject serialization."""
from datetime import datetime, timezone

from app.core.config import get_settings
from app.ml.intelligence_bridge import evaluate_member4_freshness
from app.models.enums import FreshnessStatus, ImageSourceType, ObservationType
from app.models.inventory import InventoryObject
from app.schemas.object import (
    BoundingBox,
    FreshnessFactors,
    FreshnessReport,
    InventoryObjectOut,
    ObjectImageOut,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class FreshnessService:
    """Computes temporal location freshness honestly without claiming guaranteed presence."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def calculate(self, obj: InventoryObject, now: datetime | None = None) -> FreshnessReport:
        now_utc = _ensure_utc(now or datetime.now(timezone.utc))
        last_verified = _ensure_utc(obj.last_verified_at)
        days_since = max(0, (now_utc - last_verified).days)

        observations = sorted(
            obj.observations or [],
            key=lambda o: _ensure_utc(o.observed_at),
            reverse=True,
        )
        latest_obs = observations[0] if observations else None

        newer_location_image = False
        if obj.location and obj.location.last_scanned_at is not None:
            newer_location_image = _ensure_utc(obj.location.last_scanned_at) > last_verified

        redetected = bool(
            latest_obs and latest_obs.observation_type == ObservationType.REDETECTED.value
        )

        reported_moved_by: str | None = None
        missing_in_latest_scan = False
        if latest_obs is not None:
            if latest_obs.observation_type == ObservationType.MISSING_IN_SCAN.value:
                missing_in_latest_scan = True
            elif (
                latest_obs.observation_type == ObservationType.MOVED.value
                and _ensure_utc(latest_obs.observed_at) >= last_verified
                and latest_obs.location_id == obj.location_id
            ):
                # Reported moved without a confirmed new destination
                reported_moved_by = (
                    latest_obs.observed_by.full_name
                    if getattr(latest_obs, "observed_by", None) is not None
                    else "Household member"
                )

        # Delegate to Member 4 LocationFreshnessEngine when present in the monorepo
        m4_report = evaluate_member4_freshness(
            object_id=obj.id,
            last_confirmed_at=last_verified,
            latest_observation_at=(
                _ensure_utc(latest_obs.observed_at) if latest_obs is not None else None
            ),
            newer_location_image_exists=newer_location_image,
            redetected_in_newer_photo=redetected,
            missing_in_latest_scan=missing_in_latest_scan,
            user_reported_moved=reported_moved_by is not None,
            reported_moved_by=reported_moved_by,
            recent_days=self.settings.FRESHNESS_RECENT_DAYS,
            needs_verification_days=self.settings.FRESHNESS_NEEDS_VERIFICATION_DAYS,
            now=now_utc,
        )
        if m4_report is not None:
            return FreshnessReport(
                object_id=m4_report["object_id"],
                score=m4_report["score"],
                status=FreshnessStatus(m4_report["status"]),
                label=m4_report["label"],
                disclaimer=m4_report["disclaimer"],
                factors=FreshnessFactors(**m4_report["factors"]),
                last_verified_at=last_verified,
            )

        # Standalone fallback score calculation (0..100)
        score = 100
        score -= min(65, days_since * 2)
        if newer_location_image and not redetected:
            score -= 20
        if redetected:
            score = min(100, score + 10)
        if missing_in_latest_scan:
            score -= 35
        if reported_moved_by is not None:
            score -= 45
        score = max(0, min(100, score))

        if reported_moved_by is not None or missing_in_latest_scan:
            status = FreshnessStatus.POSSIBLY_MOVED
            label = "Possibly Moved"
            disclaimer = (
                "A recent scan or member report suggests this item may have been moved. "
                "Please verify its current physical location."
            )
        elif days_since > self.settings.FRESHNESS_NEEDS_VERIFICATION_DAYS or score < 35:
            status = FreshnessStatus.OUTDATED
            label = "Location Information Outdated"
            disclaimer = (
                "Location record is outdated and cannot confirm physical presence. "
                "Re-verify or rescan the storage area."
            )
        elif (
            days_since > self.settings.FRESHNESS_RECENT_DAYS
            or newer_location_image
            or score < 70
        ):
            status = FreshnessStatus.NEEDS_VERIFICATION
            label = "Needs Verification"
            disclaimer = (
                "Based on the last recorded observation only — physical presence is not guaranteed."
            )
        else:
            status = FreshnessStatus.RECENTLY_VERIFIED
            label = "Recently Verified"
            disclaimer = (
                "Last recorded location was recently verified, though items can still be moved at any time."
            )

        return FreshnessReport(
            object_id=obj.id,
            score=score,
            status=status,
            label=label,
            disclaimer=disclaimer,
            factors=FreshnessFactors(
                days_since_verification=days_since,
                newer_location_image_exists=newer_location_image,
                redetected_in_latest_scan=redetected,
                reported_moved_by=reported_moved_by,
            ),
            last_verified_at=last_verified,
        )

    def serialize_object(
        self,
        obj: InventoryObject,
        location_path: str,
    ) -> InventoryObjectOut:
        images_out: list[ObjectImageOut] = []
        primary_url: str | None = None
        for img in obj.images or []:
            bbox_model = BoundingBox(**img.bbox) if isinstance(img.bbox, dict) else None
            img_out = ObjectImageOut(
                id=img.id,
                object_id=img.object_id,
                storage_path=img.storage_path,
                image_url=img.image_url,
                thumbnail_url=img.thumbnail_url,
                is_primary=img.is_primary,
                bbox=bbox_model,
                source_type=ImageSourceType(img.source_type),
                captured_at=img.captured_at,
            )
            images_out.append(img_out)
            if img.is_primary and primary_url is None:
                primary_url = img.image_url

        if primary_url is None and images_out:
            primary_url = images_out[0].image_url

        freshness = self.calculate(obj)
        return InventoryObjectOut(
            id=obj.id,
            household_id=obj.household_id,
            location_id=obj.location_id,
            location_path=location_path,
            name=obj.name,
            category=obj.category,
            description=obj.description,
            color=obj.color,
            brand=obj.brand,
            tags=list(obj.tags or []),
            quantity=obj.quantity,
            is_archived=obj.is_archived,
            is_document=obj.is_document,
            ocr_extracted_text=obj.ocr_extracted_text,
            ocr_redacted=obj.ocr_redacted,
            primary_image_url=primary_url,
            images=images_out,
            freshness=freshness,
            last_verified_at=obj.last_verified_at,
            created_by=obj.created_by or "",
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )
