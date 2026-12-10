"""Unified IntelligenceHub orchestrating Tasks 1 through 5 cleanly."""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

from ..comparison.engine import ComparisonConfig, InventoryComparisonEngine
from ..freshness.config import FreshnessConfig
from ..freshness.engine import LocationFreshnessEngine
from ..history.service import LocationHistoryService
from ..recommendations.engine import (
    RecommendationConfig,
    RelatedObjectRecommendationEngine,
)
from ..schemas import (
    ComparisonReport,
    ConfirmationStatus,
    DetectedItemInput,
    FreshnessInput,
    FreshnessReport,
    InventoryItemSnapshot,
    LocationHistorySummary,
    LocationObservationRecord,
    ObjectRecommendation,
    ObservationType,
    ReconciliationRequest,
    ReconciliationResult,
    SearchEventRecord,
    VoiceSearchResponse,
)
from ..utils.time_utils import ensure_utc
from ..voice.providers import STTProvider
from ..voice.service import SemanticSearchEngineProtocol, VoiceSearchService


class IntelligenceHub:
    """High-level facade coordinating freshness, history, comparison, recommendations, and voice.

    Designed to operate independently with JSON/in-memory data today and integrate
    seamlessly with Member 2's PostgreSQL repositories and Member 3's ML pipelines.
    """

    def __init__(
        self,
        *,
        freshness_config: FreshnessConfig | None = None,
        comparison_config: ComparisonConfig | None = None,
        recommendation_config: RecommendationConfig | None = None,
        stt_provider: STTProvider | None = None,
        inventory: list[InventoryItemSnapshot] | None = None,
        observations: list[LocationObservationRecord] | None = None,
        search_events: list[SearchEventRecord] | None = None,
        location_last_scanned_at: dict[str, datetime] | None = None,
    ) -> None:
        self.freshness_engine = LocationFreshnessEngine(freshness_config)
        self.history_service = LocationHistoryService(observations)
        self.comparison_engine = InventoryComparisonEngine(comparison_config)
        self.recommendation_engine = RelatedObjectRecommendationEngine(
            recommendation_config
        )
        self.voice_service = VoiceSearchService(stt_provider=stt_provider)

        self.inventory: dict[str, InventoryItemSnapshot] = {
            item.object_id: item for item in (inventory or [])
        }
        self.search_events: list[SearchEventRecord] = list(search_events or [])
        self.location_last_scanned_at: dict[str, datetime] = {
            loc_id: ensure_utc(ts)
            for loc_id, ts in (location_last_scanned_at or {}).items()
        }

    # --- Object & Location Tracking ---

    def register_object(
        self,
        item: InventoryItemSnapshot,
        *,
        registered_by_user_id: str = "user-1",
        registered_by_name: str = "Household Member",
        observed_at: datetime | None = None,
    ) -> InventoryItemSnapshot:
        """Register an object and record its initial confirmed location observation."""
        ts = ensure_utc(observed_at or item.last_verified_at or datetime.now(timezone.utc))
        stored = item.model_copy(update={"last_verified_at": ts})
        self.inventory[stored.object_id] = stored
        self.history_service.record_observation(
            object_id=stored.object_id,
            object_name=stored.name,
            household_id=stored.household_id,
            location_id=stored.location_id,
            location_path=stored.location_path,
            observation_type=ObservationType.REGISTERED,
            confirmation_status=ConfirmationStatus.CONFIRMED,
            observed_by_user_id=registered_by_user_id,
            observed_by_name=registered_by_name,
            note=f"Registered at {stored.location_path}.",
            observed_at=ts,
        )
        return stored

    def verify_object_location(
        self,
        *,
        object_id: str,
        user_id: str = "user-1",
        user_name: str = "Household Member",
        note: str | None = None,
        observed_at: datetime | None = None,
    ) -> LocationObservationRecord:
        """Confirm an object's current recorded location and refresh its timestamp."""
        if object_id not in self.inventory:
            raise KeyError(f"Object '{object_id}' not found.")
        ts = ensure_utc(observed_at or datetime.now(timezone.utc))
        item = self.inventory[object_id]
        self.inventory[object_id] = item.model_copy(update={"last_verified_at": ts})
        return self.history_service.record_observation(
            object_id=object_id,
            object_name=item.name,
            household_id=item.household_id,
            location_id=item.location_id,
            location_path=item.location_path,
            observation_type=ObservationType.CONFIRMED,
            confirmation_status=ConfirmationStatus.CONFIRMED,
            observed_by_user_id=user_id,
            observed_by_name=user_name,
            note=note or f"Location verified at {item.location_path}.",
            observed_at=ts,
        )

    def move_object(
        self,
        *,
        object_id: str,
        new_location_id: str | None,
        new_location_path: str | None,
        confirmed: bool = True,
        user_id: str = "user-1",
        user_name: str = "Household Member",
        note: str | None = None,
        observed_at: datetime | None = None,
    ) -> LocationObservationRecord:
        """Record an object movement without erasing prior location observations.

        If `confirmed=False` or `new_location_id` is None, the item's recorded
        location is NOT overwritten; an unconfirmed move observation is appended
        so freshness reflects `Possibly Moved`.
        """
        if object_id not in self.inventory:
            raise KeyError(f"Object '{object_id}' not found.")
        ts = ensure_utc(observed_at or datetime.now(timezone.utc))
        item = self.inventory[object_id]

        if confirmed and new_location_id and new_location_path:
            self.inventory[object_id] = item.model_copy(
                update={
                    "location_id": new_location_id,
                    "location_path": new_location_path,
                    "last_verified_at": ts,
                }
            )
            return self.history_service.record_move(
                object_id=object_id,
                object_name=item.name,
                household_id=item.household_id,
                new_location_id=new_location_id,
                new_location_path=new_location_path,
                confirmed=True,
                observed_by_user_id=user_id,
                observed_by_name=user_name,
                note=note,
                observed_at=ts,
            )

        # Unconfirmed move report: keep prior location intact, log unconfirmed move
        return self.history_service.record_move(
            object_id=object_id,
            object_name=item.name,
            household_id=item.household_id,
            new_location_id=item.location_id,
            new_location_path=item.location_path,
            confirmed=False,
            observed_by_user_id=user_id,
            observed_by_name=user_name,
            note=note or "Reported possibly moved; awaiting confirmation of new location.",
            observed_at=ts,
        )

    # --- Task 1: Freshness ---

    def get_freshness(
        self,
        object_id: str,
        *,
        now: datetime | None = None,
    ) -> FreshnessReport:
        """Compute honest location freshness for a registered object from its history."""
        if object_id not in self.inventory:
            raise KeyError(f"Object '{object_id}' not found.")
        item = self.inventory[object_id]
        last_verified_obs = self.history_service.get_last_verified_observation(object_id)
        latest_obs = self.history_service.get_latest_observation(object_id)

        last_confirmed_at = (
            last_verified_obs.observed_at
            if last_verified_obs is not None
            else (item.last_verified_at or datetime.now(timezone.utc))
        )

        last_loc_scan = self.location_last_scanned_at.get(item.location_id)
        newer_location_image = bool(
            last_loc_scan is not None and ensure_utc(last_loc_scan) > ensure_utc(last_confirmed_at)
        )

        redetected = bool(
            latest_obs is not None
            and latest_obs.observation_type == ObservationType.REDETECTED
            and latest_obs.confirmation_status == ConfirmationStatus.CONFIRMED
        )
        missing_in_scan = bool(
            latest_obs is not None
            and latest_obs.observation_type == ObservationType.MISSING_IN_SCAN
            and ensure_utc(latest_obs.observed_at) >= ensure_utc(last_confirmed_at)
        )
        reported_moved = bool(
            latest_obs is not None
            and latest_obs.observation_type == ObservationType.MOVED
            and latest_obs.confirmation_status != ConfirmationStatus.CONFIRMED
            and ensure_utc(latest_obs.observed_at) >= ensure_utc(last_confirmed_at)
        )
        reported_by = latest_obs.observed_by_name if (reported_moved and latest_obs) else None

        return self.freshness_engine.evaluate(
            FreshnessInput(
                object_id=object_id,
                last_confirmed_at=last_confirmed_at,
                latest_observation_at=latest_obs.observed_at if latest_obs else None,
                newer_location_image_exists=newer_location_image,
                redetected_in_newer_photo=redetected,
                missing_in_latest_scan=missing_in_scan,
                user_reported_moved=reported_moved,
                reported_moved_by=reported_by,
            ),
            now=now,
        )

    # --- Task 2: Location History ---

    def get_location_history(self, object_id: str) -> LocationHistorySummary:
        return self.history_service.get_summary(object_id)

    # --- Task 3: Comparison & Reconciliation ---

    def compare_location_scan(
        self,
        *,
        household_id: str,
        location_id: str,
        location_path: str,
        new_detections: list[DetectedItemInput],
        previous_image_url: str | None = None,
        new_image_url: str | None = None,
        compared_at: datetime | None = None,
    ) -> ComparisonReport:
        all_hh = [
            obj for obj in self.inventory.values() if obj.household_id == household_id
        ]
        prior_at_loc = [obj for obj in all_hh if obj.location_id == location_id]
        other_locs = [obj for obj in all_hh if obj.location_id != location_id]
        return self.comparison_engine.compare(
            household_id=household_id,
            location_id=location_id,
            location_path=location_path,
            previous_inventory=prior_at_loc,
            new_detections=new_detections,
            other_location_inventory=other_locs,
            previous_image_url=previous_image_url,
            new_image_url=new_image_url,
            previous_scan_at=self.location_last_scanned_at.get(location_id),
            compared_at=compared_at,
        )

    def confirm_comparison_changes(
        self,
        request: ReconciliationRequest,
        *,
        now: datetime | None = None,
    ) -> ReconciliationResult:
        ts = ensure_utc(now or datetime.now(timezone.utc))
        self.location_last_scanned_at[request.location_id] = ts
        return self.comparison_engine.reconcile(
            request=request,
            inventory=self.inventory,
            history_service=self.history_service,
            now=ts,
        )

    # --- Task 4: Recommendations ---

    def get_recommendations(
        self,
        object_id: str,
        *,
        top_k: int = 5,
    ) -> list[ObjectRecommendation]:
        if object_id not in self.inventory:
            return []
        hh_id = self.inventory[object_id].household_id
        hh_objects = [
            obj for obj in self.inventory.values() if obj.household_id == hh_id
        ]
        return self.recommendation_engine.recommend_for_object(
            source_object_id=object_id,
            household_objects=hh_objects,
            observations=self.history_service.list_all_observations(hh_id),
            search_events=[e for e in self.search_events if e.household_id == hh_id],
            top_k=top_k,
        )

    def get_household_recommendations(
        self,
        household_id: str,
        *,
        top_k: int = 10,
    ) -> list[ObjectRecommendation]:
        hh_objects = [
            obj for obj in self.inventory.values() if obj.household_id == household_id
        ]
        return self.recommendation_engine.recommend_for_household(
            household_id=household_id,
            household_objects=hh_objects,
            observations=self.history_service.list_all_observations(household_id),
            search_events=[
                e for e in self.search_events if e.household_id == household_id
            ],
            top_k=top_k,
        )

    def log_search_event(
        self,
        *,
        household_id: str,
        user_id: str,
        query_text: str,
        matched_object_ids: list[str],
        query_type: str = "text",
        created_at: datetime | None = None,
    ) -> SearchEventRecord:
        event = SearchEventRecord(
            id=f"srch-{uuid.uuid4().hex[:10]}",
            household_id=household_id,
            user_id=user_id,
            query_type=query_type,  # type: ignore[arg-type]
            query_text=query_text,
            matched_object_ids=list(matched_object_ids),
            top_object_id=matched_object_ids[0] if matched_object_ids else None,
            created_at=ensure_utc(created_at or datetime.now(timezone.utc)),
        )
        self.search_events.append(event)
        return event

    # --- Task 5: Voice Search ---

    def voice_search(
        self,
        *,
        household_id: str,
        search_engine: SemanticSearchEngineProtocol,
        user_id: str = "user-1",
        audio_bytes: bytes | None = None,
        filename: str = "voice.wav",
        fallback_transcript: str | None = None,
        top_k: int = 10,
    ) -> VoiceSearchResponse:
        response = self.voice_service.execute_voice_search(
            household_id=household_id,
            search_engine=search_engine,
            audio_bytes=audio_bytes,
            filename=filename,
            fallback_transcript=fallback_transcript,
            top_k=top_k,
            recommendation_provider=lambda oid: self.get_recommendations(oid, top_k=5),
        )
        self.log_search_event(
            household_id=household_id,
            user_id=user_id,
            query_text=response.transcription.raw_transcript,
            matched_object_ids=[r.object_id for r in response.results[:3]],
            query_type="voice",
        )
        return response
