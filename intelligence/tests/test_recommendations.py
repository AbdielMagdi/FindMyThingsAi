"""Unit tests for Task 4: Evidence-Based Related Object Recommendations."""
from __future__ import annotations

from datetime import datetime

from app.recommendations import RelatedObjectRecommendationEngine
from app.schemas import AssociationType, InventoryItemSnapshot


def test_laptop_recommendations_backed_by_colocation_cosearch_and_history(
    sample_hub,
) -> None:
    hub, _meta = sample_hub
    recs = hub.get_recommendations("obj-laptop-001", top_k=5)
    rec_map = {r.related_object_id: r for r in recs}

    # Charger and Mouse are currently co-located AND co-searched with Laptop
    assert "obj-charger-002" in rec_map
    assert "obj-mouse-003" in rec_map
    assert rec_map["obj-charger-002"].association_type == AssociationType.BOTH
    assert rec_map["obj-charger-002"].evidence.current_co_location_count >= 1
    assert rec_map["obj-charger-002"].evidence.co_search_count >= 1

    # Laptop Bag is currently in Wardrobe, but historically co-located with Laptop AND co-searched!
    assert "obj-bag-004" in rec_map
    assert rec_map["obj-bag-004"].evidence.historical_co_location_count >= 1
    assert rec_map["obj-bag-004"].evidence.co_search_count >= 1
    assert rec_map["obj-bag-004"].association_type == AssociationType.BOTH

    # Screwdriver (in Kitchen, never co-located or co-searched with Laptop) MUST NOT be suggested!
    assert "obj-screwdriver-007" not in rec_map
    assert "obj-headphones-006" not in rec_map


def test_no_arbitrary_recommendations_without_supporting_data() -> None:
    engine = RelatedObjectRecommendationEngine()
    objects = [
        InventoryItemSnapshot(
            object_id="o1",
            household_id="hh-1",
            name="Laptop",
            category="Electronics",
            location_id="loc-a",
            location_path="Home > Office",
        ),
        InventoryItemSnapshot(
            object_id="o2",
            household_id="hh-1",
            name="Laptop Charger",
            category="Chargers & Cables",
            location_id="loc-b",
            location_path="Home > Garage",
        ),
    ]
    # Even though "Laptop" and "Laptop Charger" sound semantically related,
    # with zero co-location, zero history, and zero co-search data, return empty!
    recs = engine.recommend_for_object(
        source_object_id="o1",
        household_objects=objects,
        observations=[],
        search_events=[],
    )
    assert recs == []


def test_strict_household_isolation_in_recommendations(ref_now: datetime) -> None:
    engine = RelatedObjectRecommendationEngine()
    objects = [
        InventoryItemSnapshot(
            object_id="o1",
            household_id="hh-alpha",
            name="Camera",
            category="Electronics",
            location_id="loc-shared-id",
            location_path="Home > Shelf",
            last_verified_at=ref_now,
        ),
        InventoryItemSnapshot(
            object_id="o2",
            household_id="hh-beta",
            name="Lens",
            category="Electronics",
            location_id="loc-shared-id",
            location_path="Home > Shelf",
            last_verified_at=ref_now,
        ),
    ]
    recs = engine.recommend_for_object(
        source_object_id="o1",
        household_objects=objects,
    )
    assert recs == []
