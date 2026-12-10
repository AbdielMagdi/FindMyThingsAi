"""Task 2: Append-Only Location History Service.

Maintains immutable, timestamped location observations for household objects.
Historical observations are NEVER erased or overwritten when an object moves
or is re-verified, enabling full location audit trails and historical co-location
recommendations.
"""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

from ..schemas import (
    ConfirmationStatus,
    LocationHistorySummary,
    LocationObservationRecord,
    ObservationType,
)
from ..utils.time_utils import ensure_utc


class LocationHistoryService:
    """In-memory / injectable repository-backed append-only location history manager."""

    def __init__(
        self,
        initial_observations: list[LocationObservationRecord] | None = None,
    ) -> None:
        self._records: list[LocationObservationRecord] = []
        if initial_observations:
            for obs in initial_observations:
                self.append_observation(obs)

    def append_observation(
        self,
        observation: LocationObservationRecord,
    ) -> LocationObservationRecord:
        """Append a pre-built observation record without mutating prior history."""
        normalized = observation.model_copy(
            update={"observed_at": ensure_utc(observation.observed_at)}
        )
        self._records.append(normalized)
        return normalized

    def record_observation(
        self,
        *,
        object_id: str,
        location_id: str,
        location_path: str,
        observation_type: ObservationType = ObservationType.CONFIRMED,
        confirmation_status: ConfirmationStatus = ConfirmationStatus.CONFIRMED,
        household_id: str = "default-household",
        object_name: str | None = None,
        observed_by_user_id: str = "system",
        observed_by_name: str = "System",
        confidence: float | None = None,
        note: str | None = None,
        reference_image_url: str | None = None,
        observed_at: datetime | None = None,
    ) -> LocationObservationRecord:
        """Create and append a new immutable location observation."""
        record = LocationObservationRecord(
            id=f"obs-{uuid.uuid4().hex[:12]}",
            object_id=object_id,
            object_name=object_name,
            household_id=household_id,
            location_id=location_id,
            location_path=location_path,
            observation_type=observation_type,
            confirmation_status=confirmation_status,
            observed_by_user_id=observed_by_user_id,
            observed_by_name=observed_by_name,
            confidence=confidence,
            note=note,
            reference_image_url=reference_image_url,
            observed_at=ensure_utc(observed_at or datetime.now(timezone.utc)),
        )
        self._records.append(record)
        return record

    def record_move(
        self,
        *,
        object_id: str,
        new_location_id: str,
        new_location_path: str,
        confirmed: bool = True,
        household_id: str = "default-household",
        object_name: str | None = None,
        observed_by_user_id: str = "user-1",
        observed_by_name: str = "Household Member",
        note: str | None = None,
        reference_image_url: str | None = None,
        observed_at: datetime | None = None,
    ) -> LocationObservationRecord:
        """Append a move observation while preserving every earlier location entry."""
        status = (
            ConfirmationStatus.CONFIRMED if confirmed else ConfirmationStatus.UNCONFIRMED
        )
        return self.record_observation(
            object_id=object_id,
            object_name=object_name,
            household_id=household_id,
            location_id=new_location_id,
            location_path=new_location_path,
            observation_type=ObservationType.MOVED,
            confirmation_status=status,
            observed_by_user_id=observed_by_user_id,
            observed_by_name=observed_by_name,
            note=note or (
                f"Confirmed move to {new_location_path}."
                if confirmed
                else f"Reported possible move toward {new_location_path} (awaiting confirmation)."
            ),
            reference_image_url=reference_image_url,
            observed_at=observed_at,
        )

    def get_history(
        self,
        object_id: str,
        *,
        descending: bool = False,
        confirmed_only: bool = False,
    ) -> list[LocationObservationRecord]:
        """Return all observations for an object ordered chronologically (never destructive)."""
        items = [r for r in self._records if r.object_id == object_id]
        if confirmed_only:
            items = [
                r for r in items if r.confirmation_status == ConfirmationStatus.CONFIRMED
            ]
        items.sort(key=lambda r: ensure_utc(r.observed_at), reverse=descending)
        return items

    def get_summary(self, object_id: str) -> LocationHistorySummary:
        """Return a structured summary including last confirmed location and full trail."""
        chronological = self.get_history(object_id, descending=False)
        confirmed = [
            r
            for r in chronological
            if r.confirmation_status == ConfirmationStatus.CONFIRMED
            and r.observation_type != ObservationType.MISSING_IN_SCAN
        ]
        latest_confirmed = confirmed[-1] if confirmed else None
        distinct_paths: list[str] = []
        for rec in chronological:
            if rec.location_path not in distinct_paths:
                distinct_paths.append(rec.location_path)

        object_name = next(
            (r.object_name for r in reversed(chronological) if r.object_name),
            None,
        )

        return LocationHistorySummary(
            object_id=object_id,
            object_name=object_name,
            total_observations=len(chronological),
            current_confirmed_location_id=(
                latest_confirmed.location_id if latest_confirmed else None
            ),
            current_confirmed_location_path=(
                latest_confirmed.location_path if latest_confirmed else None
            ),
            last_verified_at=latest_confirmed.observed_at if latest_confirmed else None,
            distinct_locations_visited=distinct_paths,
            observations=chronological,
        )

    def get_last_verified_observation(
        self,
        object_id: str,
    ) -> LocationObservationRecord | None:
        """Return the most recent confirmed non-missing observation for an object."""
        confirmed = [
            r
            for r in self.get_history(object_id, descending=True)
            if r.confirmation_status == ConfirmationStatus.CONFIRMED
            and r.observation_type != ObservationType.MISSING_IN_SCAN
        ]
        return confirmed[0] if confirmed else None

    def get_latest_observation(self, object_id: str) -> LocationObservationRecord | None:
        """Return the latest observation of any type for an object."""
        items = self.get_history(object_id, descending=True)
        return items[0] if items else None

    def format_timeline(self, object_id: str) -> str:
        """Render a human-readable numbered timeline (e.g. for CLI or academic reports)."""
        summary = self.get_summary(object_id)
        header = summary.object_name or object_id
        if not summary.observations:
            return f"{header}: No recorded location observations."
        lines = [f"{header}:"]
        for idx, obs in enumerate(summary.observations, start=1):
            ts = ensure_utc(obs.observed_at).strftime("%Y-%m-%d %H:%M UTC")
            lines.append(
                f"{idx}. {obs.location_path} "
                f"[{obs.observation_type.value} | {obs.confirmation_status.value} | {ts}]"
            )
        return "\n".join(lines)

    def list_all_observations(
        self,
        household_id: str | None = None,
    ) -> list[LocationObservationRecord]:
        """Return all observations, optionally filtered by household."""
        if household_id is None:
            return list(self._records)
        return [r for r in self._records if r.household_id == household_id]
