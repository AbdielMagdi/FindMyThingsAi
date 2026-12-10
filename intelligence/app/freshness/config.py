"""Transparent, configurable thresholds and scoring weights for Location Freshness."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FreshnessConfig:
    """Configurable rules governing temporal location freshness scoring.

    All penalties and bonuses are transparent integers applied to a 0-100 scale.
    """

    base_score: int = 100

    # Age thresholds (in days since last confirmation)
    recently_verified_max_days: int = 7
    needs_verification_max_days: int = 30

    # Score thresholds
    recently_verified_min_score: int = 70
    outdated_max_score: int = 34

    # Transparent scoring weights
    age_decay_per_day: float = 2.0
    max_age_penalty: int = 65
    newer_image_not_redetected_penalty: int = 20
    missing_in_scan_penalty: int = 35
    user_reported_moved_penalty: int = 45
    redetected_bonus: int = 10
