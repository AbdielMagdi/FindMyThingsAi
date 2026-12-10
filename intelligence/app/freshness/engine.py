"""Task 1: Location Freshness Intelligence Engine.

Calculates an honest, rule-based location freshness score and status from
temporal and observational signals. Never claims an object is definitely
physically present at its last recorded location.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .config import FreshnessConfig
from ..schemas import FreshnessFactors, FreshnessInput, FreshnessReport, FreshnessStatus
from ..utils.time_utils import days_between, ensure_utc, parse_timestamp


STATUS_LABELS: dict[FreshnessStatus, str] = {
    FreshnessStatus.RECENTLY_VERIFIED: "Recently Verified",
    FreshnessStatus.NEEDS_VERIFICATION: "Needs Verification",
    FreshnessStatus.POSSIBLY_MOVED: "Possibly Moved",
    FreshnessStatus.OUTDATED: "Outdated",
}

STATUS_DISCLAIMERS: dict[FreshnessStatus, str] = {
    FreshnessStatus.RECENTLY_VERIFIED: (
        "Last recorded location was recently verified, though household items "
        "can be moved at any time; physical presence is not guaranteed."
    ),
    FreshnessStatus.NEEDS_VERIFICATION: (
        "Based on prior observation only — physical presence cannot be guaranteed. "
        "Please verify or rescan the storage area."
    ),
    FreshnessStatus.POSSIBLY_MOVED: (
        "Recent scan evidence or a household member report suggests this item may "
        "have moved. Please verify its current physical location before assuming it is still there."
    ),
    FreshnessStatus.OUTDATED: (
        "Location information is outdated and unreliable. Re-verify or photograph "
        "the storage area to confirm where this item is currently kept."
    ),
}


class LocationFreshnessEngine:
    """Computes transparent freshness scores and honest location status labels."""

    def __init__(self, config: FreshnessConfig | None = None) -> None:
        self.config = config or FreshnessConfig()

    def evaluate(
        self,
        data: FreshnessInput,
        *,
        now: datetime | None = None,
    ) -> FreshnessReport:
        """Compute a FreshnessReport for a single object using configurable rules."""
        now_utc = ensure_utc(now or datetime.now(timezone.utc))
        last_confirmed = ensure_utc(data.last_confirmed_at)
        latest_obs = ensure_utc(data.latest_observation_at) if data.latest_observation_at else None

        elapsed_days_float = days_between(last_confirmed, now_utc)
        elapsed_days = int(elapsed_days_float)
        elapsed_hours = round(elapsed_days_float * 24.0, 2)

        # Infer whether a newer observation exists after the last confirmation
        has_newer_unconfirmed_obs = (
            latest_obs is not None and latest_obs > last_confirmed
        )
        newer_photo_flag = data.newer_location_image_exists or (
            has_newer_unconfirmed_obs and not data.redetected_in_newer_photo
        )

        # Transparent score calculation
        breakdown: dict[str, int] = {"base_score": self.config.base_score}
        score = self.config.base_score

        age_penalty = min(
            self.config.max_age_penalty,
            int(round(elapsed_days * self.config.age_decay_per_day)),
        )
        if age_penalty > 0:
            score -= age_penalty
            breakdown["age_decay_penalty"] = -age_penalty

        if newer_photo_flag and not data.redetected_in_newer_photo:
            score -= self.config.newer_image_not_redetected_penalty
            breakdown["newer_location_image_penalty"] = (
                -self.config.newer_image_not_redetected_penalty
            )

        if data.redetected_in_newer_photo:
            score += self.config.redetected_bonus
            breakdown["redetected_in_newer_photo_bonus"] = self.config.redetected_bonus

        if data.missing_in_latest_scan:
            score -= self.config.missing_in_scan_penalty
            breakdown["missing_in_latest_scan_penalty"] = -self.config.missing_in_scan_penalty

        if data.user_reported_moved:
            score -= self.config.user_reported_moved_penalty
            breakdown["user_reported_moved_penalty"] = -self.config.user_reported_moved_penalty

        score = max(0, min(100, score))

        # Status classification (ordered by urgency / uncertainty)
        if data.user_reported_moved or data.missing_in_latest_scan:
            status = FreshnessStatus.POSSIBLY_MOVED
        elif (
            elapsed_days > self.config.needs_verification_max_days
            or score <= self.config.outdated_max_score
        ):
            status = FreshnessStatus.OUTDATED
        elif (
            elapsed_days > self.config.recently_verified_max_days
            or (newer_photo_flag and not data.redetected_in_newer_photo)
            or score < self.config.recently_verified_min_score
        ):
            status = FreshnessStatus.NEEDS_VERIFICATION
        else:
            status = FreshnessStatus.RECENTLY_VERIFIED

        reported_by = data.reported_moved_by
        if data.user_reported_moved and not reported_by:
            reported_by = "Household member"

        return FreshnessReport(
            object_id=data.object_id,
            score=score,
            status=status,
            label=STATUS_LABELS[status],
            disclaimer=STATUS_DISCLAIMERS[status],
            last_verified_at=last_confirmed,
            last_verified_date=last_confirmed.strftime("%Y-%m-%d"),
            factors=FreshnessFactors(
                days_since_verification=elapsed_days,
                hours_since_verification=elapsed_hours,
                latest_observation_at=latest_obs,
                newer_location_image_exists=newer_photo_flag,
                redetected_in_latest_scan=data.redetected_in_newer_photo,
                missing_in_latest_scan=data.missing_in_latest_scan,
                user_reported_moved=data.user_reported_moved,
                reported_moved_by=reported_by,
                score_breakdown=breakdown,
            ),
        )

    def evaluate_from_dict(
        self,
        payload: dict,
        *,
        now: datetime | None = None,
    ) -> dict:
        """JSON-friendly wrapper accepting and returning plain dictionaries."""
        last_confirmed = parse_timestamp(payload["last_confirmed_at"])
        if last_confirmed is None:
            raise ValueError("last_confirmed_at is required.")
        latest_obs = parse_timestamp(payload.get("latest_observation_at"))
        inp = FreshnessInput(
            object_id=str(payload["object_id"]),
            last_confirmed_at=last_confirmed,
            latest_observation_at=latest_obs,
            newer_location_image_exists=bool(payload.get("newer_location_image_exists", False)),
            redetected_in_newer_photo=bool(payload.get("redetected_in_newer_photo", False)),
            missing_in_latest_scan=bool(payload.get("missing_in_latest_scan", False)),
            user_reported_moved=bool(payload.get("user_reported_moved", False)),
            reported_moved_by=payload.get("reported_moved_by"),
        )
        return self.evaluate(inp, now=now).model_dump(mode="json")
