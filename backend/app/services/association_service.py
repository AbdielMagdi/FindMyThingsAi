"""Evidence-based ObjectAssociation service (co-location and co-search recommendations)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError
from app.models.enums import AssociationType
from app.models.intelligence import ObjectAssociation
from app.repositories.intelligence_repo import IntelligenceRepository
from app.repositories.object_repo import ObjectRepository
from app.schemas.intelligence import ObjectAssociationOut
from app.services.freshness_service import FreshnessService
from app.services.location_service import LocationService


def _compute_strength(co_location_count: int, co_search_count: int) -> float:
    # Saturating evidence-based score strictly in (0, 1] when evidence exists
    weighted = (co_location_count * 0.25) + (co_search_count * 0.35)
    return round(min(0.99, weighted / (weighted + 1.0) + 0.15 if weighted > 0 else 0.0), 3)


def _derive_type_and_reason(co_location_count: int, co_search_count: int, custom_reason: str | None = None) -> tuple[str, str]:
    if co_location_count > 0 and co_search_count > 0:
        assoc_type = AssociationType.BOTH.value
        default_reason = (
            f"Stored together in the same location ({co_location_count}x) "
            f"and searched in the same session ({co_search_count}x)."
        )
    elif co_search_count > 0:
        assoc_type = AssociationType.CO_SEARCHED.value
        default_reason = f"Frequently searched together in this household ({co_search_count}x)."
    else:
        assoc_type = AssociationType.CO_LOCATED.value
        default_reason = f"Stored in the same storage location ({co_location_count}x)."
    return assoc_type, (custom_reason or default_reason)


class AssociationService:
    """Maintains household-isolated related object evidence without arbitrary guesses."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.intel = IntelligenceRepository(db)
        self.objects = ObjectRepository(db)
        self.locations = LocationService(db)
        self.freshness = FreshnessService()

    def upsert_pair(
        self,
        *,
        household_id: str,
        object_a_id: str,
        object_b_id: str,
        co_location_inc: int = 0,
        co_search_inc: int = 0,
        custom_reason: str | None = None,
    ) -> ObjectAssociation:
        if object_a_id == object_b_id:
            raise BadRequestError("An object cannot be associated with itself.")
        if co_location_inc == 0 and co_search_inc == 0:
            raise BadRequestError("Association requires positive co-location or co-search evidence.")

        primary_assoc: ObjectAssociation | None = None
        for src, rel in ((object_a_id, object_b_id), (object_b_id, object_a_id)):
            existing = self.intel.get_association(household_id, src, rel)
            if existing is None:
                co_loc = co_location_inc
                co_src = co_search_inc
                assoc_type, reason = _derive_type_and_reason(co_loc, co_src, custom_reason)
                assoc = ObjectAssociation(
                    household_id=household_id,
                    source_object_id=src,
                    related_object_id=rel,
                    association_type=assoc_type,
                    strength_score=_compute_strength(co_loc, co_src),
                    co_location_count=co_loc,
                    co_search_count=co_src,
                    reason=reason,
                )
                saved = self.intel.save_association(assoc)
            else:
                existing.co_location_count += co_location_inc
                existing.co_search_count += co_search_inc
                assoc_type, reason = _derive_type_and_reason(
                    existing.co_location_count,
                    existing.co_search_count,
                    custom_reason,
                )
                existing.association_type = assoc_type
                existing.strength_score = _compute_strength(
                    existing.co_location_count, existing.co_search_count
                )
                existing.reason = reason
                saved = self.intel.save_association(existing)
            if primary_assoc is None:
                primary_assoc = saved

        assert primary_assoc is not None
        return primary_assoc

    def record_co_location(self, household_id: str, object_id: str, location_id: str) -> None:
        peers = self.objects.list_by_location(
            household_id=household_id,
            location_id=location_id,
            exclude_object_id=object_id,
        )
        for peer in peers[:15]:
            self.upsert_pair(
                household_id=household_id,
                object_a_id=object_id,
                object_b_id=peer.id,
                co_location_inc=1,
            )

    def record_co_search_session(
        self,
        household_id: str,
        user_id: str,
        matched_object_id: str,
        window_minutes: int = 30,
    ) -> None:
        recent = self.intel.get_recent_user_search_events(household_id, user_id, limit=5)
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        linked: set[str] = set()
        for ev in recent:
            if not ev.top_object_id or ev.top_object_id == matched_object_id:
                continue
            if ev.top_object_id in linked:
                continue
            created = ev.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if created < cutoff:
                continue
            # Ensure target object still exists and is active in household
            target = self.objects.get_in_household(household_id, ev.top_object_id)
            if target is None or target.is_archived:
                continue
            self.upsert_pair(
                household_id=household_id,
                object_a_id=matched_object_id,
                object_b_id=target.id,
                co_search_inc=1,
            )
            linked.add(target.id)

    def serialize_associations(
        self,
        household_id: str,
        rows: list[ObjectAssociation],
    ) -> list[ObjectAssociationOut]:
        path_map = self.locations.build_path_map(household_id)
        results: list[ObjectAssociationOut] = []
        for assoc in rows:
            if assoc.related_object is None or assoc.related_object.is_archived:
                continue
            if assoc.source_object is not None and assoc.source_object.is_archived:
                continue
            rel_obj = self.freshness.serialize_object(
                assoc.related_object,
                path_map.get(assoc.related_object.location_id, "Unknown Location"),
            )
            results.append(
                ObjectAssociationOut(
                    id=assoc.id,
                    source_object_id=assoc.source_object_id,
                    source_object_name=assoc.source_object.name if assoc.source_object else None,
                    related_object_id=assoc.related_object_id,
                    related_object=rel_obj,
                    association_type=AssociationType(assoc.association_type),
                    strength_score=assoc.strength_score,
                    co_location_count=assoc.co_location_count,
                    co_search_count=assoc.co_search_count,
                    reason=assoc.reason,
                )
            )
        return results
