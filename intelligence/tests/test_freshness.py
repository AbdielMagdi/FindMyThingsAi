"""Unit tests for Task 1: Location Freshness Intelligence."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.freshness import FreshnessConfig, LocationFreshnessEngine
from app.schemas import FreshnessInput, FreshnessStatus


def test_recently_verified_status_and_honest_disclaimer(ref_now: datetime) -> None:
    engine = LocationFreshnessEngine()
    report = engine.evaluate(
        FreshnessInput(
            object_id="obj-1",
            last_confirmed_at=ref_now - timedelta(days=1),
            latest_observation_at=ref_now - timedelta(days=1),
            newer_location_image_exists=False,
            redetected_in_newer_photo=False,
            user_reported_moved=False,
        ),
        now=ref_now,
    )

    assert report.status == FreshnessStatus.RECENTLY_VERIFIED
    assert report.label == "Recently Verified"
    assert report.score == 98
    assert report.last_verified_date == "2026-12-09"
    assert "not guaranteed" in report.disclaimer.lower()
    assert report.factors.days_since_verification == 1


def test_needs_verification_when_aging_or_newer_photo_without_redetection(
    ref_now: datetime,
) -> None:
    engine = LocationFreshnessEngine()

    # Case A: 12 days old -> Needs Verification
    aging = engine.evaluate(
        FreshnessInput(
            object_id="obj-2",
            last_confirmed_at=ref_now - timedelta(days=12),
        ),
        now=ref_now,
    )
    assert aging.status == FreshnessStatus.NEEDS_VERIFICATION
    assert aging.label == "Needs Verification"
    assert 35 <= aging.score < 80

    # Case B: Only 2 days old, but newer scan of shelf exists without re-detecting item
    newer_scan = engine.evaluate(
        FreshnessInput(
            object_id="obj-3",
            last_confirmed_at=ref_now - timedelta(days=2),
            latest_observation_at=ref_now - timedelta(hours=3),
            newer_location_image_exists=True,
            redetected_in_newer_photo=False,
        ),
        now=ref_now,
    )
    assert newer_scan.status == FreshnessStatus.NEEDS_VERIFICATION
    assert newer_scan.factors.newer_location_image_exists is True
    assert newer_scan.score == 100 - 4 - 20


def test_redetection_bonus_improves_score(ref_now: datetime) -> None:
    engine = LocationFreshnessEngine()
    without_redetect = engine.evaluate(
        FreshnessInput(
            object_id="obj-4",
            last_confirmed_at=ref_now - timedelta(days=5),
            redetected_in_newer_photo=False,
        ),
        now=ref_now,
    )
    with_redetect = engine.evaluate(
        FreshnessInput(
            object_id="obj-4",
            last_confirmed_at=ref_now - timedelta(days=5),
            newer_location_image_exists=True,
            redetected_in_newer_photo=True,
        ),
        now=ref_now,
    )

    assert with_redetect.score > without_redetect.score
    assert with_redetect.status == FreshnessStatus.RECENTLY_VERIFIED
    assert with_redetect.factors.redetected_in_latest_scan is True


def test_possibly_moved_when_user_reports_move_or_missing_in_scan(
    ref_now: datetime,
) -> None:
    engine = LocationFreshnessEngine()

    moved = engine.evaluate(
        FreshnessInput(
            object_id="obj-5",
            last_confirmed_at=ref_now - timedelta(days=1),
            user_reported_moved=True,
            reported_moved_by="Maya Rivera",
        ),
        now=ref_now,
    )
    assert moved.status == FreshnessStatus.POSSIBLY_MOVED
    assert moved.label == "Possibly Moved"
    assert moved.factors.reported_moved_by == "Maya Rivera"
    assert moved.score == 100 - 2 - 45

    missing = engine.evaluate(
        FreshnessInput(
            object_id="obj-6",
            last_confirmed_at=ref_now - timedelta(days=2),
            missing_in_latest_scan=True,
        ),
        now=ref_now,
    )
    assert missing.status == FreshnessStatus.POSSIBLY_MOVED
    assert missing.score == 100 - 4 - 35


def test_outdated_when_beyond_threshold_and_configurable_rules(
    ref_now: datetime,
) -> None:
    default_engine = LocationFreshnessEngine()
    outdated = default_engine.evaluate(
        FreshnessInput(
            object_id="obj-7",
            last_confirmed_at=ref_now - timedelta(days=45),
        ),
        now=ref_now,
    )
    assert outdated.status == FreshnessStatus.OUTDATED
    assert outdated.label == "Outdated"
    assert outdated.score <= 35

    # Verify custom configurable thresholds change behavior transparently
    strict_cfg = FreshnessConfig(
        recently_verified_max_days=2,
        needs_verification_max_days=5,
        age_decay_per_day=10.0,
    )
    strict_engine = LocationFreshnessEngine(config=strict_cfg)
    strict_report = strict_engine.evaluate(
        FreshnessInput(
            object_id="obj-8",
            last_confirmed_at=ref_now - timedelta(days=6),
        ),
        now=ref_now,
    )
    assert strict_report.status == FreshnessStatus.OUTDATED


def test_evaluate_from_dict_json_interface(ref_now: datetime) -> None:
    engine = LocationFreshnessEngine()
    out = engine.evaluate_from_dict(
        {
            "object_id": "obj-json-1",
            "last_confirmed_at": "2026-12-09T10:00:00Z",
            "latest_observation_at": "2026-12-09T10:00:00Z",
            "redetected_in_newer_photo": False,
            "user_reported_moved": False,
        },
        now=ref_now,
    )
    assert out["object_id"] == "obj-json-1"
    assert out["status"] == "recently_verified"
    assert isinstance(out["score"], int)
