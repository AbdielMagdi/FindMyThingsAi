"""Unit tests for Task 2: Append-Only Location History Service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.history import LocationHistoryService
from app.schemas import ConfirmationStatus, ObservationType


def test_location_history_preserves_all_previous_locations_on_move(
    ref_now: datetime,
) -> None:
    service = LocationHistoryService()

    service.record_observation(
        object_id="obj-calc",
        object_name="Calculator",
        location_id="loc-1",
        location_path="Bedroom -> Study Table -> Drawer 1",
        observation_type=ObservationType.REGISTERED,
        confirmation_status=ConfirmationStatus.CONFIRMED,
        observed_at=ref_now - timedelta(days=10),
    )
    service.record_move(
        object_id="obj-calc",
        object_name="Calculator",
        new_location_id="loc-2",
        new_location_path="Study Room -> Desk -> Top Drawer",
        confirmed=True,
        observed_at=ref_now - timedelta(days=2),
    )

    history = service.get_history("obj-calc", descending=False)
    assert len(history) == 2
    assert history[0].location_path == "Bedroom -> Study Table -> Drawer 1"
    assert history[1].location_path == "Study Room -> Desk -> Top Drawer"
    assert history[0].confirmation_status == ConfirmationStatus.CONFIRMED
    assert history[1].confirmation_status == ConfirmationStatus.CONFIRMED

    summary = service.get_summary("obj-calc")
    assert summary.total_observations == 2
    assert summary.current_confirmed_location_id == "loc-2"
    assert summary.current_confirmed_location_path == "Study Room -> Desk -> Top Drawer"
    assert summary.distinct_locations_visited == [
        "Bedroom -> Study Table -> Drawer 1",
        "Study Room -> Desk -> Top Drawer",
    ]

    timeline = service.format_timeline("obj-calc")
    assert "Calculator:" in timeline
    assert "1. Bedroom -> Study Table -> Drawer 1" in timeline
    assert "2. Study Room -> Desk -> Top Drawer" in timeline


def test_unconfirmed_move_does_not_overwrite_last_confirmed_location(
    ref_now: datetime,
) -> None:
    service = LocationHistoryService()
    t1 = ref_now - timedelta(days=5)
    t2 = ref_now - timedelta(hours=2)

    service.record_observation(
        object_id="obj-keys",
        object_name="House Keys",
        location_id="loc-entry",
        location_path="Home -> Entryway -> Key Hook",
        observation_type=ObservationType.CONFIRMED,
        confirmation_status=ConfirmationStatus.CONFIRMED,
        observed_at=t1,
    )
    service.record_move(
        object_id="obj-keys",
        object_name="House Keys",
        new_location_id="loc-kitchen",
        new_location_path="Home -> Kitchen -> Counter",
        confirmed=False,
        observed_at=t2,
    )

    last_verified = service.get_last_verified_observation("obj-keys")
    latest = service.get_latest_observation("obj-keys")
    assert last_verified is not None
    assert latest is not None
    assert last_verified.location_id == "loc-entry"
    assert latest.location_id == "loc-kitchen"
    assert latest.confirmation_status == ConfirmationStatus.UNCONFIRMED
    assert len(service.get_history("obj-keys")) == 2
