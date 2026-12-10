"""Unit tests for Task 3: Inventory Change Detection & Human-Confirmed Reconciliation."""
from __future__ import annotations

from datetime import datetime

import pytest

from app.schemas import (
    ConfirmationStatus,
    ObservationType,
    ReconciliationRequest,
    UserChangeDecision,
)
from app.services.integration_adapters import Member3MLAdapter


def test_comparison_detects_unchanged_added_missing_and_possibly_moved(
    sample_hub,
    sample_comparison_payload,
    ref_now: datetime,
) -> None:
    hub, _meta = sample_hub
    before_count = len(hub.inventory)
    before_charger_loc = hub.inventory["obj-charger-002"].location_id
    before_headphones_loc = hub.inventory["obj-headphones-006"].location_id

    detections = Member3MLAdapter.from_yolo_detection_response(
        sample_comparison_payload["yolo_detection_response"]
    )
    report = hub.compare_location_scan(
        household_id=sample_comparison_payload["household_id"],
        location_id=sample_comparison_payload["location_id"],
        location_path=sample_comparison_payload["location_path"],
        new_detections=detections,
        compared_at=ref_now,
    )

    # Drawer 1 originally had: MacBook Pro Laptop, USB-C Laptop Charger, Wireless Mouse
    # New scan detects: laptop (unchanged), mouse (unchanged),
    # headphones (possibly_moved from Living Room), USB Hub Adapter (added)
    # Missing: USB-C Laptop Charger
    assert report.auto_applied is False
    assert report.summary.unchanged_count == 2
    assert report.summary.added_count == 1
    assert report.summary.missing_count == 1
    assert report.summary.moved_count == 1

    by_type = {item.change_type: item for item in report.items}
    assert by_type["added"].detected_label == "Hardcover Notebook"
    assert by_type["missing"].existing_object_id == "obj-charger-002"
    assert by_type["possibly_moved"].existing_object_id == "obj-headphones-006"
    assert (
        by_type["possibly_moved"].previous_location_path
        == "Home > Living Room > TV Console"
    )
    assert all(item.requires_user_confirmation for item in report.items)

    # CRITICAL SAFETY CHECK: Comparison NEVER auto-deletes or auto-mutates inventory!
    assert len(hub.inventory) == before_count
    assert hub.inventory["obj-charger-002"].is_archived is False
    assert hub.inventory["obj-charger-002"].location_id == before_charger_loc
    assert hub.inventory["obj-headphones-006"].location_id == before_headphones_loc


def test_human_confirmed_reconciliation_applies_only_confirmed_changes(
    sample_hub,
    sample_comparison_payload,
    ref_now: datetime,
) -> None:
    hub, _meta = sample_hub
    detections = Member3MLAdapter.from_yolo_detection_response(
        sample_comparison_payload["yolo_detection_response"]
    )
    report = hub.compare_location_scan(
        household_id=sample_comparison_payload["household_id"],
        location_id=sample_comparison_payload["location_id"],
        location_path=sample_comparison_payload["location_path"],
        new_detections=detections,
        compared_at=ref_now,
    )

    added_item = next(i for i in report.items if i.change_type == "added")
    missing_item = next(i for i in report.items if i.change_type == "missing")
    moved_item = next(i for i in report.items if i.change_type == "possibly_moved")
    unchanged_items = [i for i in report.items if i.change_type == "unchanged"]

    req = ReconciliationRequest(
        comparison_id=report.comparison_id,
        household_id=report.household_id,
        location_id=report.location_id,
        location_path=report.location_path,
        confirmed_by_user_id="user-alex",
        confirmed_by_name="Alex Rivera",
        decisions=[
            # Confirm adding Hardcover Notebook
            UserChangeDecision(
                temp_id=added_item.temp_id,
                action="confirm_add",
                object_name="Hardcover Notebook",
                category="Stationery",
            ),
            # Do NOT delete missing charger — flag as possibly moved
            UserChangeDecision(
                temp_id=missing_item.temp_id,
                action="mark_possibly_moved",
                object_id=missing_item.existing_object_id,
            ),
            # Confirm headphones moved from Living Room into Study Table Drawer 1
            UserChangeDecision(
                temp_id=moved_item.temp_id,
                action="confirm_moved",
                object_id=moved_item.existing_object_id,
                new_location_id=report.location_id,
                new_location_path=report.location_path,
            ),
            # Confirm laptop still present
            UserChangeDecision(
                temp_id=unchanged_items[0].temp_id,
                action="keep_present",
                object_id=unchanged_items[0].existing_object_id,
            ),
            # Ignore second unchanged item
            UserChangeDecision(
                temp_id=unchanged_items[1].temp_id,
                action="ignore",
            ),
        ],
    )

    result = hub.confirm_comparison_changes(req, now=ref_now)
    assert result.added_count == 1
    assert result.moved_count == 1
    assert result.ignored_count == 1
    assert result.history_entries_created == 4

    # Added object exists and has initial registered history
    new_id = result.created_object_ids[0]
    assert hub.inventory[new_id].name == "Hardcover Notebook"
    assert len(hub.history_service.get_history(new_id)) == 1

    # Missing charger was NOT deleted — freshness now reports Possibly Moved
    assert "obj-charger-002" in hub.inventory
    assert hub.inventory["obj-charger-002"].is_archived is False
    charger_freshness = hub.get_freshness("obj-charger-002", now=ref_now)
    assert charger_freshness.status.value == "possibly_moved"

    # Headphones moved to Drawer 1 AND history entry was appended
    assert hub.inventory["obj-headphones-006"].location_id == report.location_id
    hp_history = hub.history_service.get_history("obj-headphones-006")
    assert hp_history[-1].observation_type == ObservationType.MOVED
    assert hp_history[-1].confirmation_status == ConfirmationStatus.CONFIRMED


def test_reconcile_rejects_invalid_confirm_add_without_name(sample_hub) -> None:
    hub, _meta = sample_hub
    bad_req = ReconciliationRequest(
        comparison_id="cmp-invalid",
        household_id="hh-rivera-001",
        location_id="loc-study-drawer-1",
        location_path="Home > Bedroom > Study Table > Drawer 1",
        decisions=[UserChangeDecision(temp_id="t1", action="confirm_add")],
    )
    with pytest.raises(ValueError, match="object_name"):
        hub.confirm_comparison_changes(bad_req)
