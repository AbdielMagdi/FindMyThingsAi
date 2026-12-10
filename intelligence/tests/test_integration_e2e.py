"""Task 6 & Task 7: Cross-Member Integration Adapters, Standalone FastAPI & E2E Tests."""
from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from app.schemas import InventoryItemSnapshot, ReconciliationRequest, UserChangeDecision
from app.services.integration_adapters import (
    Member1MobileAdapter,
    Member2BackendAdapter,
    Member3MLAdapter,
)
from main import create_app


def test_member3_clip_image_similarity_adapter(sample_hub, ref_now: datetime) -> None:
    hub, inv_data = sample_hub
    hh_id = inv_data["household_id"]

    # Query vector close to the Black Scientific Calculator embedding
    query_vec = [0.21, 0.17, 0.89, 0.31, 0.10, 0.12]
    hits = Member3MLAdapter.rank_image_embedding_query(
        query_embedding=query_vec,
        inventory=hub.inventory,
        household_id=hh_id,
        top_k=3,
        freshness_provider=lambda oid: hub.get_freshness(oid, now=ref_now),
    )

    assert len(hits) >= 1
    assert hits[0].object_id == "obj-calc-005"
    assert hits[0].match_type == "visual"
    assert hits[0].relevance_score > 0.95
    assert hits[0].freshness is not None


def test_member2_and_member1_contract_adapters(
    sample_hub,
    sample_comparison_payload,
    sample_search_engine,
    ref_now: datetime,
) -> None:
    hub, inv_data = sample_hub
    hh_id = inv_data["household_id"]

    # 1. Member 2 FreshnessReport JSON contract
    fresh = hub.get_freshness("obj-laptop-001", now=ref_now)
    m2_fresh = Member2BackendAdapter.to_backend_freshness_report(fresh)
    assert set(m2_fresh.keys()) == {
        "object_id",
        "score",
        "status",
        "label",
        "disclaimer",
        "factors",
        "last_verified_at",
    }
    assert set(m2_fresh["factors"].keys()) == {
        "days_since_verification",
        "newer_location_image_exists",
        "redetected_in_latest_scan",
        "reported_moved_by",
    }

    # 2. Member 2 LocationObservationOut JSON contract
    hist = hub.history_service.get_history("obj-calc-005")
    m2_obs = Member2BackendAdapter.to_backend_location_observation(hist[0])
    assert m2_obs["object_id"] == "obj-calc-005"
    assert m2_obs["observation_type"] == "registered"

    # 3. Member 1 Mobile SearchResponse JSON contract
    voice_resp = hub.voice_search(
        household_id=hh_id,
        search_engine=sample_search_engine,
        fallback_transcript="Where is my MacBook Pro laptop?",
    )
    m1_search = Member1MobileAdapter.to_mobile_search_response(
        voice_response=voice_resp,
        search_event_id="srch-e2e-001",
        inventory=hub.inventory,
        freshness_provider=lambda oid: hub.get_freshness(oid, now=ref_now),
    )
    assert m1_search["query_type"] == "voice"
    assert m1_search["total_results"] >= 1
    assert m1_search["results"][0]["object"]["id"] == "obj-laptop-001"
    assert len(m1_search["recommendations"]) >= 1

    # 4. Member 1 Mobile ComparisonReport & Member 2 ConfirmChangesRequest
    dets = Member3MLAdapter.from_yolo_detection_response(
        sample_comparison_payload["yolo_detection_response"]
    )
    cmp_report = hub.compare_location_scan(
        household_id=hh_id,
        location_id=sample_comparison_payload["location_id"],
        location_path=sample_comparison_payload["location_path"],
        new_detections=dets,
        compared_at=ref_now,
    )
    m1_cmp = Member1MobileAdapter.to_mobile_comparison_report(
        report=cmp_report,
        inventory=hub.inventory,
        freshness_provider=lambda oid: hub.get_freshness(oid, now=ref_now),
    )
    assert m1_cmp["summary"]["added_count"] == 1
    assert m1_cmp["summary"]["missing_count"] == 1
    assert m1_cmp["summary"]["moved_count"] == 1

    reconcile_req = ReconciliationRequest(
        comparison_id=cmp_report.comparison_id,
        household_id=hh_id,
        location_id=cmp_report.location_id,
        location_path=cmp_report.location_path,
        decisions=[
            UserChangeDecision(
                temp_id=cmp_report.items[0].temp_id,
                action="keep_present",
                object_id=cmp_report.items[0].existing_object_id,
            )
        ],
    )
    m2_confirm = Member2BackendAdapter.to_backend_confirm_changes_request(reconcile_req)
    assert m2_confirm["comparison_id"] == cmp_report.comparison_id
    assert len(m2_confirm["actions"]) == 1


def test_standalone_fastapi_end_to_end_workflows(sample_comparison_payload) -> None:
    app = create_app(load_sample_data=True)
    client = TestClient(app)

    # 1. Health endpoint
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # 2. Freshness endpoint
    fresh_resp = client.get("/api/v1/intelligence/freshness/obj-laptop-001")
    assert fresh_resp.status_code == 200
    assert "disclaimer" in fresh_resp.json()

    # 3. Location history endpoint
    hist_resp = client.get("/api/v1/intelligence/history/obj-calc-005")
    assert hist_resp.status_code == 200
    assert hist_resp.json()["total_observations"] == 2

    # 4. Compare + Confirm Changes
    cmp_resp = client.post(
        "/api/v1/intelligence/compare",
        json={
            "household_id": sample_comparison_payload["household_id"],
            "location_id": sample_comparison_payload["location_id"],
            "location_path": sample_comparison_payload["location_path"],
            "yolo_detection_response": sample_comparison_payload["yolo_detection_response"],
        },
    )
    assert cmp_resp.status_code == 200
    cmp_body = cmp_resp.json()
    assert cmp_body["summary"]["added_count"] == 1
    assert cmp_body["summary"]["missing_count"] == 1
    assert cmp_body["summary"]["moved_count"] == 1

    added = next(i for i in cmp_body["items"] if i["change_type"] == "added")
    confirm_resp = client.post(
        "/api/v1/intelligence/confirm-changes",
        json={
            "comparison_id": cmp_body["comparison_id"],
            "household_id": cmp_body["household_id"],
            "location_id": cmp_body["location_id"],
            "location_path": cmp_body["location_path"],
            "decisions": [
                {
                    "temp_id": added["temp_id"],
                    "action": "confirm_add",
                    "object_name": "Hardcover Notebook",
                    "category": "Stationery",
                }
            ],
        },
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["added_count"] == 1

    # 5. Recommendations endpoint
    recs_resp = client.get("/api/v1/intelligence/recommendations/obj-laptop-001")
    assert recs_resp.status_code == 200
    rec_names = [r["related_object_name"] for r in recs_resp.json()]
    assert "USB-C Laptop Charger" in rec_names

    # 6. Voice search endpoint (transcript & audio upload)
    voice_json = client.post(
        "/api/v1/voice/search/transcript",
        json={
            "household_id": "hh-rivera-001",
            "transcript": "Where did I keep my headphones?",
        },
    )
    assert voice_json.status_code == 200
    assert voice_json.json()["results"][0]["object_id"] == "obj-headphones-006"

    voice_upload = client.post(
        "/api/v1/voice/search",
        data={"household_id": "hh-rivera-001"},
        files={"audio": ("voice_charger.wav", b"fake-audio", "audio/wav")},
    )
    assert voice_upload.status_code == 200
    assert voice_upload.json()["results"][0]["object_id"] == "obj-charger-002"

    # 7. Register new object programmatically and verify location tracking
    hub = app.state.hub
    hub.register_object(
        InventoryItemSnapshot(
            object_id="obj-passport-999",
            household_id="hh-rivera-001",
            name="Passport Folder",
            category="Documents",
            location_id="loc-wardrobe-top",
            location_path="Home > Bedroom > Wardrobe > Top Shelf",
            tags=["passport", "document", "travel"],
        )
    )
    assert len(hub.history_service.get_history("obj-passport-999")) == 1
