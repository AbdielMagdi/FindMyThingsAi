"""Intelligence service: freshness, history, recommendations, change confirmation, dashboard."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.core.exceptions import BadRequestError, NotFoundError
from app.ml.service import _try_index_object_vectors, remove_object_from_vector_index
from app.models.enums import FreshnessStatus, HouseholdRole, ObservationType
from app.models.intelligence import LocationObservation
from app.models.inventory import InventoryObject
from app.models.user import User
from app.repositories.household_repo import HouseholdRepository
from app.repositories.intelligence_repo import IntelligenceRepository
from app.repositories.location_repo import LocationRepository
from app.repositories.object_repo import ObjectRepository
from app.schemas.intelligence import (
    ConfirmChangesRequest,
    ConfirmChangesResponse,
    CreateAssociationRequest,
    DashboardStatsOut,
    LocationObservationOut,
    ObjectAssociationOut,
    SearchEventOut,
)
from app.schemas.object import FreshnessReport
from app.services.association_service import AssociationService
from app.services.freshness_service import FreshnessService
from app.services.location_service import LocationService


class IntelligenceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.households = HouseholdRepository(db)
        self.locations = LocationRepository(db)
        self.objects = ObjectRepository(db)
        self.intel = IntelligenceRepository(db)
        self.location_service = LocationService(db)
        self.freshness_service = FreshnessService()
        self.association_service = AssociationService(db)

    def get_freshness_report(self, user: User, object_id: str) -> FreshnessReport:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.VIEWER)
        return self.freshness_service.calculate(obj)

    def get_location_history(self, user: User, object_id: str) -> list[LocationObservationOut]:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.VIEWER)

        path_map = self.location_service.build_path_map(obj.household_id)
        observations = self.intel.list_observations_for_object(object_id)
        return [
            LocationObservationOut(
                id=obs.id,
                object_id=obs.object_id,
                location_id=obs.location_id,
                location_path=path_map.get(obs.location_id, "Unknown Location"),
                observed_by_user_id=obs.observed_by_user_id or "",
                observed_by_name=obs.observed_by.full_name if obs.observed_by else "System",
                observation_type=ObservationType(obs.observation_type),
                confidence=obs.confidence,
                note=obs.note,
                reference_image_url=obs.reference_image_url,
                observed_at=obs.observed_at,
            )
            for obs in observations
        ]

    def get_recommendations_for_object(self, user: User, object_id: str) -> list[ObjectAssociationOut]:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.VIEWER)
        rows = self.intel.list_associations_for_object(obj.household_id, object_id)
        return self.association_service.serialize_associations(obj.household_id, rows)

    def get_household_recommendations(self, user: User, household_id: str) -> list[ObjectAssociationOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        rows = self.intel.list_associations_for_household(household_id)
        return self.association_service.serialize_associations(household_id, rows)

    def create_or_update_association(
        self,
        user: User,
        payload: CreateAssociationRequest,
    ) -> ObjectAssociationOut:
        ensure_household_access(self.db, payload.household_id, user, HouseholdRole.MEMBER)
        src = self.objects.get_in_household(payload.household_id, payload.source_object_id)
        rel = self.objects.get_in_household(payload.household_id, payload.related_object_id)
        if src is None or rel is None:
            raise BadRequestError("Both objects must exist within the same household.")

        co_loc = payload.co_location_increment
        co_src = payload.co_search_increment
        if co_loc == 0 and co_src == 0:
            co_loc = 1

        saved = self.association_service.upsert_pair(
            household_id=payload.household_id,
            object_a_id=src.id,
            object_b_id=rel.id,
            co_location_inc=co_loc,
            co_search_inc=co_src,
            custom_reason=payload.reason,
        )
        self.db.commit()
        rows = self.intel.list_associations_for_object(payload.household_id, src.id, limit=20)
        for row in self.association_service.serialize_associations(payload.household_id, rows):
            if row.id == saved.id:
                return row
        raise NotFoundError("Association could not be serialized.")

    def confirm_changes(
        self,
        user: User,
        payload: ConfirmChangesRequest,
    ) -> ConfirmChangesResponse:
        """Persist human-confirmed storage comparison actions without auto-deleting items."""
        location = self.locations.get_by_id(payload.location_id)
        if location is None:
            raise NotFoundError("Storage location not found.")
        ensure_household_access(self.db, location.household_id, user, HouseholdRole.MEMBER)

        now = datetime.now(timezone.utc)
        location.last_scanned_at = now
        self.locations.save(location)

        updated_count = 0
        added_count = 0
        history_entries = 0

        for item in payload.actions:
            if item.action == "ignore":
                continue

            if item.action == "confirm_add":
                if not item.object_name:
                    raise BadRequestError("confirm_add action requires object_name.")
                new_obj = InventoryObject(
                    household_id=location.household_id,
                    location_id=location.id,
                    name=item.object_name.strip(),
                    category=(item.category or "Other").strip(),
                    tags=[],
                    quantity=1,
                    is_archived=False,
                    is_document=False,
                    last_verified_at=now,
                    created_by=user.id,
                )
                new_obj = self.objects.create(new_obj)
                self.intel.create_observation(
                    LocationObservation(
                        object_id=new_obj.id,
                        location_id=location.id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.REGISTERED.value,
                        note=f"Confirmed addition from storage comparison ({payload.comparison_id}).",
                        observed_at=now,
                    )
                )
                self.association_service.record_co_location(
                    household_id=location.household_id,
                    object_id=new_obj.id,
                    location_id=location.id,
                )
                added_count += 1
                history_entries += 1
                continue

            if not item.object_id:
                raise BadRequestError(f"Action '{item.action}' requires object_id.")

            obj = self.objects.get_in_household(location.household_id, item.object_id)
            if obj is None:
                raise NotFoundError(f"Object '{item.object_id}' not found in this household.")

            if item.action == "keep_present":
                obj.last_verified_at = now
                self.intel.create_observation(
                    LocationObservation(
                        object_id=obj.id,
                        location_id=obj.location_id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.REDETECTED.value,
                        note=f"Confirmed present during storage comparison ({payload.comparison_id}).",
                        observed_at=now,
                    )
                )
                self.objects.save(obj)
                updated_count += 1
                history_entries += 1

            elif item.action == "mark_possibly_moved":
                self.intel.create_observation(
                    LocationObservation(
                        object_id=obj.id,
                        location_id=obj.location_id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.MISSING_IN_SCAN.value,
                        note=f"Not detected during comparison ({payload.comparison_id}); marked possibly moved.",
                        observed_at=now,
                    )
                )
                updated_count += 1
                history_entries += 1

            elif item.action == "confirm_moved":
                if not item.new_location_id:
                    raise BadRequestError("confirm_moved action requires new_location_id.")
                dest = self.locations.get_in_household(location.household_id, item.new_location_id)
                if dest is None:
                    raise BadRequestError("Destination location does not exist in this household.")
                obj.location_id = dest.id
                obj.last_verified_at = now
                self.intel.create_observation(
                    LocationObservation(
                        object_id=obj.id,
                        location_id=dest.id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.MOVED.value,
                        note=f"Confirmed moved via comparison ({payload.comparison_id}).",
                        observed_at=now,
                    )
                )
                self.intel.create_observation(
                    LocationObservation(
                        object_id=obj.id,
                        location_id=dest.id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.CONFIRMED.value,
                        note="Destination confirmed after move.",
                        observed_at=now,
                    )
                )
                self.objects.save(obj)
                self.association_service.record_co_location(
                    household_id=location.household_id,
                    object_id=obj.id,
                    location_id=dest.id,
                )
                updated_count += 1
                history_entries += 2

            elif item.action == "archive":
                obj.is_archived = True
                self.objects.save(obj)
                self.intel.create_observation(
                    LocationObservation(
                        object_id=obj.id,
                        location_id=obj.location_id,
                        observed_by_user_id=user.id,
                        observation_type=ObservationType.MANUAL_UPDATE.value,
                        note=f"Explicitly archived by user during comparison ({payload.comparison_id}).",
                        observed_at=now,
                    )
                )
                updated_count += 1
                history_entries += 1

        self.db.commit()
        path_map = self.location_service.build_path_map(location.household_id)
        for item in payload.actions:
            if item.action == "archive" and item.object_id:
                remove_object_from_vector_index(item.object_id)
            elif item.action == "confirm_moved" and item.object_id:
                moved_obj = self.objects.get_in_household(location.household_id, item.object_id)
                if moved_obj is not None:
                    _try_index_object_vectors(
                        obj=moved_obj,
                        location_path=path_map.get(moved_obj.location_id, "Unknown Location"),
                    )
        return ConfirmChangesResponse(
            updated_count=updated_count,
            added_count=added_count,
            history_entries_created=history_entries,
            message=f"Applied {added_count} addition(s) and {updated_count} update(s) with {history_entries} history entries.",
        )

    def get_dashboard(self, user: User, household_id: str) -> DashboardStatsOut:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        household = self.households.get_by_id(household_id)
        assert household is not None

        active_objects = self.objects.list_filtered(household_id=household_id, include_archived=False)
        path_map = self.location_service.build_path_map(household_id)
        serialized = [
            self.freshness_service.serialize_object(obj, path_map.get(obj.location_id, "Unknown Location"))
            for obj in active_objects
        ]

        verification_queue = [
            item
            for item in serialized
            if item.freshness.status != FreshnessStatus.RECENTLY_VERIFIED
        ]
        verification_queue.sort(key=lambda item: item.freshness.score)

        recent_objects = sorted(serialized, key=lambda item: item.created_at, reverse=True)[:5]
        recent_searches_rows = self.intel.list_search_events(household_id, limit=6)
        recent_searches = [
            SearchEventOut(
                id=ev.id,
                household_id=ev.household_id,
                user_id=ev.user_id or "",
                query_type=ev.query_type,  # type: ignore[arg-type]
                query_text=ev.query_text,
                result_count=ev.result_count,
                top_object_id=ev.top_object_id,
                top_object_name=ev.top_object_name,
                created_at=ev.created_at,
            )
            for ev in recent_searches_rows
        ]

        return DashboardStatsOut(
            active_household_name=household.name,
            total_objects=len(serialized),
            total_locations=self.locations.count_by_household(household_id),
            items_needing_verification=len(verification_queue),
            recent_objects=recent_objects,
            recent_searches=recent_searches,
            verification_queue=verification_queue[:8],
        )
