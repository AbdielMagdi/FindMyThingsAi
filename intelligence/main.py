"""FindMyThings AI - Member 4 Intelligence & Integration Standalone FastAPI Service.

Provides:
- Interactive Swagger UI at `/docs` and ReDoc at `/redoc`
- Standalone REST APIs for Freshness, Location History, Inventory Change Comparison,
  Human-Confirmed Reconciliation, Related-Object Recommendations, and Voice Search
- Optional `--demo` CLI mode to run a full walkthrough using `sample_data/*.json`

Zero modifications to Member 1 (`mobile/`), Member 2 (`backend/`), or Member 3 (`backend/app/ml/`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.schemas import (
    ComparisonReport,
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
    VoiceSearchResponse,
    VoiceTranscriptionResult,
)
from app.services.integration_adapters import (
    Member1MobileAdapter,
    Member2BackendAdapter,
    Member3MLAdapter,
    MockSemanticSearchEngine,
)
from app.services.intelligence_hub import IntelligenceHub
from app.voice.providers import (
    STTUnavailableError,
    create_best_available_stt_provider,
)
from sample_data.sample_loader import build_sample_hub, load_json


class RecordObservationBody(BaseModel):
    object_id: str
    object_name: str | None = None
    household_id: str = "hh-rivera-001"
    location_id: str
    location_path: str
    observation_type: ObservationType = ObservationType.CONFIRMED
    confirmed: bool = True
    observed_by_user_id: str = "user-1"
    observed_by_name: str = "Household Member"
    note: str | None = None


class MoveObjectBody(BaseModel):
    new_location_id: str | None = None
    new_location_path: str | None = None
    confirmed: bool = True
    user_id: str = "user-1"
    user_name: str = "Household Member"
    note: str | None = None


class CompareScanBody(BaseModel):
    household_id: str
    location_id: str
    location_path: str
    detections: list[DetectedItemInput] = Field(default_factory=list)
    yolo_detection_response: dict[str, Any] | None = None
    previous_image_url: str | None = None
    new_image_url: str | None = None


class VoiceTextQueryBody(BaseModel):
    household_id: str
    transcript: str = Field(..., min_length=1, max_length=500)
    user_id: str = "user-1"
    top_k: int = Field(default=10, ge=1, le=50)


def create_app(*, load_sample_data: bool = True) -> FastAPI:
    """Create the standalone Member 4 FastAPI application."""
    app = FastAPI(
        title="FindMyThings AI — Intelligence & Integration Module (Member 4)",
        description=(
            "Independent, reusable intelligence engine providing Temporal Location Freshness, "
            "Append-Only Location History, Visual Inventory Change Comparison & Human-Confirmed "
            "Reconciliation, Evidence-Based Recommendations, and Decoupled Voice Search."
        ),
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if load_sample_data:
        hub, _meta = build_sample_hub()
    else:
        hub = IntelligenceHub(stt_provider=create_best_available_stt_provider())

    search_engine = MockSemanticSearchEngine(
        inventory_provider=lambda: hub.inventory,
        freshness_provider=lambda oid: hub.get_freshness(oid),
    )

    app.state.hub = hub
    app.state.search_engine = search_engine

    @app.get("/health", tags=["System"])
    def health_check() -> dict[str, Any]:
        stt_provider = hub.voice_service.stt_provider
        return {
            "status": "ok",
            "module": "findmythings-intelligence-member4",
            "version": "1.0.0",
            "registered_objects": len(hub.inventory),
            "history_observations": len(hub.history_service.list_all_observations()),
            "stt_provider": stt_provider.provider_name if stt_provider else None,
            "stt_available": bool(stt_provider and stt_provider.is_available()),
        }

    # --- Task 1: Location Freshness ---

    @app.post(
        "/api/v1/intelligence/freshness/evaluate",
        response_model=FreshnessReport,
        tags=["Task 1: Freshness"],
        summary="Calculate transparent location freshness score from explicit input signals",
    )
    def evaluate_freshness(payload: FreshnessInput) -> FreshnessReport:
        return hub.freshness_engine.evaluate(payload)

    @app.get(
        "/api/v1/intelligence/freshness/{object_id}",
        response_model=FreshnessReport,
        tags=["Task 1: Freshness"],
        summary="Compute location freshness for an object tracked in the hub",
    )
    def get_object_freshness(object_id: str) -> FreshnessReport:
        try:
            return hub.get_freshness(object_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # --- Task 2: Location History ---

    @app.get(
        "/api/v1/intelligence/history/{object_id}",
        response_model=LocationHistorySummary,
        tags=["Task 2: Location History"],
        summary="Retrieve full append-only location history and last confirmed location",
    )
    def get_location_history(object_id: str) -> LocationHistorySummary:
        return hub.get_location_history(object_id)

    @app.post(
        "/api/v1/intelligence/history/observations",
        response_model=LocationObservationRecord,
        status_code=201,
        tags=["Task 2: Location History"],
        summary="Append an immutable location observation without erasing past history",
    )
    def append_observation(body: RecordObservationBody) -> LocationObservationRecord:
        from app.schemas import ConfirmationStatus

        return hub.history_service.record_observation(
            object_id=body.object_id,
            object_name=body.object_name,
            household_id=body.household_id,
            location_id=body.location_id,
            location_path=body.location_path,
            observation_type=body.observation_type,
            confirmation_status=(
                ConfirmationStatus.CONFIRMED
                if body.confirmed
                else ConfirmationStatus.UNCONFIRMED
            ),
            observed_by_user_id=body.observed_by_user_id,
            observed_by_name=body.observed_by_name,
            note=body.note,
        )

    @app.post(
        "/api/v1/intelligence/objects/{object_id}/move",
        response_model=LocationObservationRecord,
        tags=["Task 2: Location History"],
        summary="Record a confirmed or unconfirmed object move while preserving history",
    )
    def record_object_move(object_id: str, body: MoveObjectBody) -> LocationObservationRecord:
        try:
            return hub.move_object(
                object_id=object_id,
                new_location_id=body.new_location_id,
                new_location_path=body.new_location_path,
                confirmed=body.confirmed,
                user_id=body.user_id,
                user_name=body.user_name,
                note=body.note,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # --- Task 3: Inventory Comparison & Reconciliation ---

    @app.post(
        "/api/v1/intelligence/compare",
        response_model=ComparisonReport,
        tags=["Task 3: Change Detection"],
        summary="Compare previous storage inventory against new detections (no auto-delete)",
    )
    def compare_inventory(body: CompareScanBody) -> ComparisonReport:
        detections = list(body.detections)
        if body.yolo_detection_response is not None:
            detections.extend(
                Member3MLAdapter.from_yolo_detection_response(body.yolo_detection_response)
            )
        return hub.compare_location_scan(
            household_id=body.household_id,
            location_id=body.location_id,
            location_path=body.location_path,
            new_detections=detections,
            previous_image_url=body.previous_image_url,
            new_image_url=body.new_image_url,
        )

    @app.post(
        "/api/v1/intelligence/confirm-changes",
        response_model=ReconciliationResult,
        tags=["Task 3: Change Detection"],
        summary="Apply ONLY user-confirmed additions, moves, verifications, or archives",
    )
    def confirm_changes(request: ReconciliationRequest) -> ReconciliationResult:
        try:
            return hub.confirm_comparison_changes(request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # --- Task 4: Related Object Recommendations ---

    @app.get(
        "/api/v1/intelligence/recommendations/{object_id}",
        response_model=list[ObjectRecommendation],
        tags=["Task 4: Recommendations"],
        summary="Evidence-backed related object recommendations for a specific item",
    )
    def get_object_recommendations(
        object_id: str,
        top_k: int = Query(default=5, ge=1, le=20),
    ) -> list[ObjectRecommendation]:
        return hub.get_recommendations(object_id, top_k=top_k)

    @app.get(
        "/api/v1/intelligence/recommendations",
        response_model=list[ObjectRecommendation],
        tags=["Task 4: Recommendations"],
        summary="Top evidence-backed related object pairs in a household",
    )
    def get_household_recommendations(
        household_id: str = Query(...),
        top_k: int = Query(default=10, ge=1, le=30),
    ) -> list[ObjectRecommendation]:
        return hub.get_household_recommendations(household_id, top_k=top_k)

    # --- Task 5: Voice Search ---

    @app.post(
        "/api/v1/voice/transcribe",
        response_model=VoiceTranscriptionResult,
        tags=["Task 5: Voice Search"],
        summary="Transcribe uploaded voice audio and normalize query for semantic search",
    )
    async def transcribe_voice(
        audio: UploadFile = File(...),
        language: str = Form(default="en"),
    ) -> VoiceTranscriptionResult:
        audio_bytes = await audio.read()
        try:
            return hub.voice_service.transcribe_audio(
                audio_bytes=audio_bytes,
                filename=audio.filename or "voice.wav",
                language=language,
            )
        except STTUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/v1/voice/search",
        response_model=VoiceSearchResponse,
        tags=["Task 5: Voice Search"],
        summary="Run decoupled voice search (audio file or transcript) -> semantic retrieval",
    )
    async def voice_search_multipart(
        household_id: str = Form(...),
        transcript: str | None = Form(default=None),
        audio: UploadFile | None = File(default=None),
        user_id: str = Form(default="user-1"),
        top_k: int = Form(default=10),
    ) -> VoiceSearchResponse:
        audio_bytes = await audio.read() if audio is not None else None
        try:
            return hub.voice_search(
                household_id=household_id,
                search_engine=search_engine,
                user_id=user_id,
                audio_bytes=audio_bytes,
                filename=audio.filename if audio and audio.filename else "voice.wav",
                fallback_transcript=transcript,
                top_k=top_k,
            )
        except STTUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/v1/voice/search/transcript",
        response_model=VoiceSearchResponse,
        tags=["Task 5: Voice Search"],
        summary="Run voice query pipeline from a text transcript (JSON body)",
    )
    def voice_search_json(body: VoiceTextQueryBody) -> VoiceSearchResponse:
        return hub.voice_search(
            household_id=body.household_id,
            search_engine=search_engine,
            user_id=body.user_id,
            fallback_transcript=body.transcript,
            top_k=body.top_k,
        )

    # --- Task 6: Integration Helpers ---

    @app.get(
        "/api/v1/integration/mobile/recommendations/{object_id}",
        tags=["Task 6: Integration Adapters"],
        summary="Return recommendations formatted strictly for Member 1 Mobile contract",
    )
    def mobile_recommendations(object_id: str) -> list[dict[str, Any]]:
        recs = hub.get_recommendations(object_id)
        return Member1MobileAdapter.to_mobile_recommendations(
            recommendations=recs,
            inventory=hub.inventory,
            freshness_provider=lambda oid: hub.get_freshness(oid),
        )

    @app.get(
        "/api/v1/integration/backend/freshness/{object_id}",
        tags=["Task 6: Integration Adapters"],
        summary="Return freshness formatted strictly for Member 2 Backend FreshnessReport",
    )
    def backend_freshness(object_id: str) -> dict[str, Any]:
        try:
            report = hub.get_freshness(object_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Member2BackendAdapter.to_backend_freshness_report(report)

    @app.get(
        "/api/v1/inventory",
        response_model=list[InventoryItemSnapshot],
        tags=["Inventory Snapshot"],
        summary="Inspect active mock inventory loaded in standalone mode",
    )
    def list_inventory() -> list[InventoryItemSnapshot]:
        return list(hub.inventory.values())

    return app


app = create_app(load_sample_data=True)


def run_cli_demo() -> None:
    """Run a clean end-to-end console demonstration of all Member 4 capabilities."""
    hub, inv_data = build_sample_hub()
    ref_now = datetime.fromisoformat(
        inv_data["reference_now"].replace("Z", "+00:00")
    ).astimezone(timezone.utc)
    hh_id = inv_data["household_id"]
    search_engine = MockSemanticSearchEngine(
        inventory_provider=lambda: hub.inventory,
        freshness_provider=lambda oid: hub.get_freshness(oid, now=ref_now),
    )

    print("=== FindMyThings AI — Member 4 Intelligence Demo ===")
    print("\n1. Location Freshness Intelligence:")
    for oid in ("obj-laptop-001", "obj-bag-004", "obj-screwdriver-007"):
        rep = hub.get_freshness(oid, now=ref_now)
        print(
            f"   - {hub.inventory[oid].name}: score={rep.score}, "
            f"status={rep.label}, last_verified={rep.last_verified_date}"
        )

    print("\n2. Append-Only Location History:")
    print(hub.history_service.format_timeline("obj-calc-005"))

    print("\n3. Inventory Change Detection (YOLO JSON -> Comparison Report):")
    scan_data = load_json("mock_comparison_scan.json")
    detections = Member3MLAdapter.from_yolo_detection_response(
        scan_data["yolo_detection_response"]
    )
    report = hub.compare_location_scan(
        household_id=hh_id,
        location_id=scan_data["location_id"],
        location_path=scan_data["location_path"],
        new_detections=detections,
        compared_at=ref_now,
    )
    print(
        f"   Summary: unchanged={report.summary.unchanged_count}, "
        f"added={report.summary.added_count}, missing={report.summary.missing_count}, "
        f"possibly_moved={report.summary.moved_count} (auto_applied={report.auto_applied})"
    )

    print("\n4. Evidence-Based Related Object Recommendations (for Laptop):")
    for rec in hub.get_recommendations("obj-laptop-001", top_k=5):
        print(
            f"   - {rec.related_object_name} (score={rec.strength_score}, "
            f"type={rec.association_type.value}): {rec.reason}"
        )

    print("\n5. Decoupled Voice Search:")
    voice_resp = hub.voice_search(
        household_id=hh_id,
        search_engine=search_engine,
        audio_bytes=b"MOCK_AUDIO:Where is my USB-C charger?",
        filename="voice_charger.wav",
    )
    print(
        json.dumps(
            {
                "raw_transcript": voice_resp.transcription.raw_transcript,
                "normalized_query": voice_resp.transcription.normalized_query,
                "top_hit": (
                    voice_resp.results[0].name if voice_resp.results else None
                ),
                "location": (
                    voice_resp.results[0].location_path if voice_resp.results else None
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FindMyThings AI Member 4 Intelligence Module")
    parser.add_argument("--demo", action="store_true", help="Run standalone CLI walkthrough")
    args = parser.parse_args()
    if args.demo:
        run_cli_demo()
    else:
        import uvicorn

        uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
