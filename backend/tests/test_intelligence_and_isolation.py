"""Tests for household data isolation, search logging, associations, freshness, and ML contracts."""
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers

TINY_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def test_household_data_isolation_strict(client: TestClient) -> None:
    alice_h, _ = register_and_get_headers(client, "alice@example.com", "Alice")
    bob_h, _ = register_and_get_headers(client, "bob@example.com", "Bob")

    hh_a = client.post("/api/v1/households", headers=alice_h, json={"name": "Alice Home"}).json()["id"]
    loc_a = client.post(
        "/api/v1/locations",
        headers=alice_h,
        json={"household_id": hh_a, "name": "Safe Box", "location_type": "box"},
    ).json()["id"]
    obj_a = client.post(
        "/api/v1/objects",
        headers=alice_h,
        json={"household_id": hh_a, "location_id": loc_a, "name": "Passport", "category": "Documents & Bills"},
    ).json()["id"]

    # Bob MUST NOT be able to access any resource belonging to Alice's household
    assert client.get(f"/api/v1/households/{hh_a}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/households/{hh_a}/members", headers=bob_h).status_code == 403
    assert client.get("/api/v1/locations/hierarchy", headers=bob_h, params={"household_id": hh_a}).status_code == 403
    assert client.get(f"/api/v1/locations/{loc_a}", headers=bob_h).status_code == 403
    assert client.get("/api/v1/objects", headers=bob_h, params={"household_id": hh_a}).status_code == 403
    assert client.get(f"/api/v1/objects/{obj_a}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/intelligence/freshness/{obj_a}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/intelligence/history/{obj_a}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/intelligence/recommendations/{obj_a}", headers=bob_h).status_code == 403
    assert client.get("/api/v1/dashboard", headers=bob_h, params={"household_id": hh_a}).status_code == 403
    assert client.post(
        "/api/v1/ai/search/text",
        headers=bob_h,
        json={"household_id": hh_a, "query": "Passport"},
    ).status_code == 403


def test_search_events_co_location_co_search_confirm_changes_and_ml_503(client: TestClient) -> None:
    headers, _ = register_and_get_headers(client, "intel@example.com", "Intel User")
    hh_id = client.post("/api/v1/households", headers=headers, json={"name": "Tech Loft"}).json()["id"]
    desk_id = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Study Desk", "location_type": "furniture"},
    ).json()["id"]
    bag_id = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Backpack", "location_type": "box"},
    ).json()["id"]

    # Register Laptop + Charger in Study Desk -> automatic co_located association
    laptop = client.post(
        "/api/v1/objects",
        headers=headers,
        json={
            "household_id": hh_id,
            "location_id": desk_id,
            "name": "MacBook Pro Laptop",
            "category": "Electronics",
            "tags": ["laptop", "work"],
        },
    ).json()
    charger = client.post(
        "/api/v1/objects",
        headers=headers,
        json={
            "household_id": hh_id,
            "location_id": desk_id,
            "name": "Laptop Charger",
            "category": "Chargers & Cables",
            "tags": ["charger", "usb-c"],
        },
    ).json()
    mouse = client.post(
        "/api/v1/objects",
        headers=headers,
        json={
            "household_id": hh_id,
            "location_id": bag_id,
            "name": "Wireless Mouse",
            "category": "Accessories",
            "tags": ["mouse"],
        },
    ).json()
    warranty = client.post(
        "/api/v1/objects",
        headers=headers,
        json={
            "household_id": hh_id,
            "location_id": desk_id,
            "name": "Laptop Warranty Card",
            "category": "Documents & Bills",
            "is_document": True,
            "store_ocr_text": True,
            "ocr_extracted_text": "AppleCare Warranty Valid Until 2028 Serial [REDACTED]",
        },
    ).json()

    # Co-location recommendation exists immediately for laptop -> charger
    recs = client.get(f"/api/v1/intelligence/recommendations/{laptop['id']}", headers=headers).json()
    rec_ids = {r["related_object_id"] for r in recs}
    assert charger["id"] in rec_ids

    # Text search logs SearchEvent and returns recommendations
    s1 = client.post(
        "/api/v1/ai/search/text",
        headers=headers,
        json={"household_id": hh_id, "query": "Where is my laptop?"},
    )
    assert s1.status_code == 200
    s1_body = s1.json()
    assert s1_body["total_results"] >= 1
    assert s1_body["search_event_id"]

    # Second search for mouse in the same session builds co-search association with laptop
    s2 = client.post(
        "/api/v1/ai/search/text",
        headers=headers,
        json={"household_id": hh_id, "query": "Find my wireless mouse"},
    )
    assert s2.status_code == 200
    mouse_recs = client.get(f"/api/v1/intelligence/recommendations/{mouse['id']}", headers=headers).json()
    assert any(r["association_type"] in ("co_searched", "both") for r in mouse_recs)

    # OCR-only document search
    ocr_search = client.post(
        "/api/v1/ai/search/text",
        headers=headers,
        json={"household_id": hh_id, "query": "AppleCare 2028", "documents_only": True},
    )
    assert ocr_search.status_code == 200
    assert ocr_search.json()["results"][0]["object"]["id"] == warranty["id"]

    # Voice search with transcript logs query_type='voice'
    voice_search = client.post(
        "/api/v1/ai/search/voice",
        headers=headers,
        data={"household_id": hh_id, "transcript": "Where did I keep my charger?"},
    )
    assert voice_search.status_code == 200
    assert voice_search.json()["query_type"] == "voice"
    assert voice_search.json()["transcribed_text"] == "Where did I keep my charger?"

    # Search events endpoint lists all logged queries
    events = client.get("/api/v1/search/events", headers=headers, params={"household_id": hh_id}).json()
    assert len(events) >= 4

    # Confirm inventory changes updates history without auto-deleting
    confirm = client.post(
        "/api/v1/intelligence/confirm-changes",
        headers=headers,
        json={
            "comparison_id": "cmp-001",
            "location_id": desk_id,
            "actions": [
                {"temp_id": "t1", "action": "confirm_add", "object_name": "USB Hub", "category": "Accessories"},
                {"temp_id": "t2", "action": "mark_possibly_moved", "object_id": charger["id"]},
                {"temp_id": "t3", "action": "keep_present", "object_id": laptop["id"]},
            ],
        },
    )
    assert confirm.status_code == 200
    assert confirm.json()["added_count"] == 1
    assert confirm.json()["updated_count"] == 2
    assert confirm.json()["history_entries_created"] == 3

    # Charger freshness now reflects possibly_moved & appears in dashboard verification queue
    fresh = client.get(f"/api/v1/intelligence/freshness/{charger['id']}", headers=headers).json()
    assert fresh["status"] == "possibly_moved"
    assert "physical presence" in fresh["disclaimer"].lower() or "verify" in fresh["disclaimer"].lower()

    history = client.get(f"/api/v1/intelligence/history/{charger['id']}", headers=headers).json()
    assert len(history) == 2
    assert history[0]["observation_type"] == "missing_in_scan"

    dash = client.get("/api/v1/dashboard", headers=headers, params={"household_id": hh_id}).json()
    assert dash["active_household_name"] == "Tech Loft"
    assert dash["total_objects"] == 5
    assert dash["total_locations"] == 2
    assert dash["items_needing_verification"] >= 1

    # Unloaded Member 3 ML endpoints return explicit 503 (never fabricated dummy AI outputs)
    assert (
        client.post(
            "/api/v1/ai/detect",
            headers=headers,
            data={"household_id": hh_id},
            files={"file": ("shelf.jpg", TINY_JPEG, "image/jpeg")},
        ).status_code
        == 503
    )
    assert (
        client.post(
            "/api/v1/ai/search/image",
            headers=headers,
            data={"household_id": hh_id},
            files={"file": ("ref.jpg", TINY_JPEG, "image/jpeg")},
        ).status_code
        == 503
    )
    assert (
        client.post(
            "/api/v1/intelligence/compare",
            headers=headers,
            data={"household_id": hh_id, "location_id": desk_id},
            files={"file": ("after.jpg", TINY_JPEG, "image/jpeg")},
        ).status_code
        == 503
    )
