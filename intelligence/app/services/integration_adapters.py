"""Task 6: Cross-Member Integration Adapters (Members 1, 2, 3 <-> Member 4).

Provides zero-rewrite JSON/Python adapters between:
- Member 3 (YOLO detection, CLIP embeddings, Sentence Transformers + FAISS)
- Member 2 (FastAPI REST schemas & `ml_registry.stt`)
- Member 1 (React Native Mobile `src/types/api.ts` contracts)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from ..schemas import (
    BoundingBox,
    ComparisonReport,
    DetectedItemInput,
    FreshnessReport,
    InventoryItemSnapshot,
    LocationObservationRecord,
    ObjectRecommendation,
    ReconciliationRequest,
    SemanticSearchPayload,
    VoiceSearchResponse,
    VoiceSearchResultItem,
)
from ..utils.text_utils import cosine_similarity, extract_keywords, label_similarity
from ..utils.time_utils import format_iso_utc
from ..voice.providers import BackendSpeechToTextAdapter, STTProvider


class MockSemanticSearchEngine:
    """Decoupled mock semantic + lexical search engine used until Member 3 is wired live.

    Implements `SemanticSearchEngineProtocol` so swapping in Member 3's
    `MultimodalRetriever` requires changing only the injected search engine instance.
    """

    def __init__(
        self,
        *,
        inventory_provider: Callable[[], dict[str, InventoryItemSnapshot]],
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> None:
        self._inventory_provider = inventory_provider
        self._freshness_provider = freshness_provider

    def search(self, payload: SemanticSearchPayload) -> list[VoiceSearchResultItem]:
        inventory = self._inventory_provider()
        query_terms = set(payload.keywords) | set(
            extract_keywords(payload.semantic_query, remove_stopwords=True)
        )
        if not query_terms:
            query_terms = set(extract_keywords(payload.raw_transcript, remove_stopwords=False))

        scored: list[tuple[float, str, InventoryItemSnapshot]] = []
        for item in inventory.values():
            if item.is_archived or item.household_id != payload.household_id:
                continue
            if payload.documents_only and item.category.lower() not in {
                "documents",
                "document",
                "warranty",
                "receipts",
                "bills",
            }:
                continue

            lex = label_similarity(
                detected_label=payload.semantic_query,
                candidate_name=item.name,
                candidate_tags=item.tags,
                candidate_category=item.category,
            )
            item_tokens = set(
                extract_keywords(
                    f"{item.name} {item.category} {' '.join(item.tags)} {item.location_path}",
                    remove_stopwords=False,
                )
            )
            overlap = len(query_terms & item_tokens) / max(1, len(query_terms))
            score = round(max(lex, 0.75 * overlap + 0.25 * lex), 4)
            if score >= 0.30:
                match_type = "hybrid" if (lex >= 0.55 and overlap > 0) else "semantic"
                scored.append((score, match_type, item))

        scored.sort(key=lambda t: t[0], reverse=True)
        results: list[VoiceSearchResultItem] = []
        for score, match_type, item in scored[: payload.top_k]:
            freshness = (
                self._freshness_provider(item.object_id)
                if self._freshness_provider is not None
                else None
            )
            results.append(
                VoiceSearchResultItem(
                    object_id=item.object_id,
                    name=item.name,
                    category=item.category,
                    location_path=item.location_path,
                    relevance_score=min(1.0, score),
                    match_type=match_type,  # type: ignore[arg-type]
                    last_verified_at=item.last_verified_at,
                    freshness=freshness,
                )
            )
        return results


class Member3MLAdapter:
    """Adapts Member 3 YOLO detection and CLIP/FAISS search payloads into Member 4 models."""

    @staticmethod
    def from_yolo_detection_response(
        yolo_response: dict[str, Any],
        crop_embeddings: dict[str, list[float]] | None = None,
    ) -> list[DetectedItemInput]:
        """Convert Member 3 `DetectionResponseOut` / `YOLOObjectDetector.detect()` JSON."""
        embeddings = crop_embeddings or {}
        detections: list[DetectedItemInput] = []
        for idx, raw in enumerate(yolo_response.get("detections", [])):
            det_id = str(raw.get("detection_id") or f"det-{idx}")
            bbox_raw = raw.get("bbox")
            bbox = BoundingBox(**bbox_raw) if isinstance(bbox_raw, dict) else None
            detections.append(
                DetectedItemInput(
                    detection_id=det_id,
                    label=str(raw.get("label") or raw.get("raw_label") or "unknown"),
                    category=str(raw.get("category") or "Other"),
                    confidence=float(raw.get("confidence", 0.0)),
                    bbox=bbox,
                    embedding=raw.get("embedding") or embeddings.get(det_id),
                    cropped_image_url=raw.get("cropped_image_url"),
                )
            )
        return detections

    @staticmethod
    def from_clip_faiss_hits(
        *,
        hits: list[tuple[str, float]],
        inventory: dict[str, InventoryItemSnapshot],
        household_id: str,
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> list[VoiceSearchResultItem]:
        """Convert Member 3 CLIP + FAISS `(object_id, cosine_score)` hits into rich results."""
        results: list[VoiceSearchResultItem] = []
        for obj_id, score in hits:
            item = inventory.get(obj_id)
            if item is None or item.is_archived or item.household_id != household_id:
                continue
            freshness = (
                freshness_provider(item.object_id)
                if freshness_provider is not None
                else None
            )
            results.append(
                VoiceSearchResultItem(
                    object_id=item.object_id,
                    name=item.name,
                    category=item.category,
                    location_path=item.location_path,
                    relevance_score=round(max(0.0, min(1.0, float(score))), 4),
                    match_type="visual",
                    last_verified_at=item.last_verified_at,
                    freshness=freshness,
                )
            )
        return results

    @staticmethod
    def rank_image_embedding_query(
        *,
        query_embedding: list[float],
        inventory: dict[str, InventoryItemSnapshot],
        household_id: str,
        top_k: int = 5,
        min_score: float = 0.35,
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> list[VoiceSearchResultItem]:
        """Pure-Python CLIP cosine similarity adapter when FAISS is not loaded."""
        hits: list[tuple[str, float]] = []
        for obj_id, item in inventory.items():
            if item.is_archived or item.household_id != household_id:
                continue
            sim = cosine_similarity(query_embedding, item.embedding)
            if sim is not None and sim >= min_score:
                hits.append((obj_id, sim))
        hits.sort(key=lambda t: t[1], reverse=True)
        return Member3MLAdapter.from_clip_faiss_hits(
            hits=hits[:top_k],
            inventory=inventory,
            household_id=household_id,
            freshness_provider=freshness_provider,
        )


class Member2BackendAdapter:
    """Adapts Member 4 outputs to Member 2 FastAPI Pydantic schemas & MLRegistry."""

    @staticmethod
    def to_backend_freshness_report(report: FreshnessReport) -> dict[str, Any]:
        """Format to match `backend/app/schemas/object.py::FreshnessReport`."""
        return {
            "object_id": report.object_id,
            "score": report.score,
            "status": report.status.value,
            "label": report.label,
            "disclaimer": report.disclaimer,
            "factors": {
                "days_since_verification": report.factors.days_since_verification,
                "newer_location_image_exists": report.factors.newer_location_image_exists,
                "redetected_in_latest_scan": report.factors.redetected_in_latest_scan,
                "reported_moved_by": report.factors.reported_moved_by,
            },
            "last_verified_at": format_iso_utc(report.last_verified_at),
        }

    @staticmethod
    def to_backend_location_observation(obs: LocationObservationRecord) -> dict[str, Any]:
        """Format to match `backend/app/schemas/intelligence.py::LocationObservationOut`."""
        return {
            "id": obs.id,
            "object_id": obs.object_id,
            "location_id": obs.location_id,
            "location_path": obs.location_path,
            "observed_by_user_id": obs.observed_by_user_id,
            "observed_by_name": obs.observed_by_name,
            "observation_type": obs.observation_type.value,
            "confidence": obs.confidence,
            "note": obs.note,
            "reference_image_url": obs.reference_image_url,
            "observed_at": format_iso_utc(obs.observed_at),
        }

    @staticmethod
    def to_backend_confirm_changes_request(req: ReconciliationRequest) -> dict[str, Any]:
        """Format to match `backend/app/schemas/intelligence.py::ConfirmChangesRequest`."""
        return {
            "comparison_id": req.comparison_id,
            "location_id": req.location_id,
            "actions": [
                {
                    "temp_id": d.temp_id,
                    "action": d.action,
                    "object_id": d.object_id,
                    "object_name": d.object_name,
                    "category": d.category,
                    "new_location_id": d.new_location_id,
                }
                for d in req.decisions
            ],
        }

    @staticmethod
    def create_ml_registry_stt_provider(
        stt_provider: STTProvider,
        language: str = "en",
    ) -> BackendSpeechToTextAdapter:
        """Create a drop-in provider for `backend.app.ml.registry.ml_registry.stt`."""
        return BackendSpeechToTextAdapter(provider=stt_provider, language=language)


class Member1MobileAdapter:
    """Formats Member 4 responses to match `mobile/src/types/api.ts` contracts."""

    @staticmethod
    def _serialize_mobile_object(
        item: InventoryItemSnapshot,
        freshness: FreshnessReport | None = None,
    ) -> dict[str, Any]:
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        verified_iso = format_iso_utc(item.last_verified_at) if item.last_verified_at else now_iso
        return {
            "id": item.object_id,
            "household_id": item.household_id,
            "location_id": item.location_id,
            "location_path": item.location_path,
            "name": item.name,
            "category": item.category,
            "description": None,
            "color": None,
            "brand": None,
            "tags": list(item.tags),
            "quantity": 1,
            "is_archived": item.is_archived,
            "is_document": item.category.lower() == "documents",
            "ocr_extracted_text": None,
            "ocr_redacted": False,
            "primary_image_url": item.primary_image_url,
            "images": [],
            "freshness": (
                Member2BackendAdapter.to_backend_freshness_report(freshness)
                if freshness is not None
                else None
            ),
            "last_verified_at": verified_iso,
            "created_by": "system",
            "created_at": verified_iso,
            "updated_at": verified_iso,
        }

    @staticmethod
    def to_mobile_search_response(
        *,
        voice_response: VoiceSearchResponse,
        search_event_id: str,
        inventory: dict[str, InventoryItemSnapshot],
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> dict[str, Any]:
        """Format VoiceSearchResponse to match `mobile/src/types/api.ts::SearchResponse`."""
        results_out: list[dict[str, Any]] = []
        for res in voice_response.results:
            item = inventory.get(res.object_id)
            if item is None:
                continue
            freshness = res.freshness or (
                freshness_provider(item.object_id) if freshness_provider else None
            )
            results_out.append(
                {
                    "object": Member1MobileAdapter._serialize_mobile_object(item, freshness),
                    "relevance_score": res.relevance_score,
                    "match_type": res.match_type,
                    "matched_snippet": voice_response.transcription.normalized_query,
                }
            )

        recs_out = Member1MobileAdapter.to_mobile_recommendations(
            recommendations=voice_response.recommendations,
            inventory=inventory,
            freshness_provider=freshness_provider,
        )

        return {
            "query_type": "voice",
            "query_text": voice_response.transcription.normalized_query,
            "transcribed_text": voice_response.transcription.raw_transcript,
            "total_results": len(results_out),
            "search_event_id": search_event_id,
            "results": results_out,
            "recommendations": recs_out,
        }

    @staticmethod
    def to_mobile_comparison_report(
        *,
        report: ComparisonReport,
        inventory: dict[str, InventoryItemSnapshot],
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> dict[str, Any]:
        """Format ComparisonReport to match `mobile/src/types/api.ts::ComparisonReport`."""
        items_out: list[dict[str, Any]] = []
        for entry in report.items:
            existing_serialized = None
            if entry.existing_object_id and entry.existing_object_id in inventory:
                obj = inventory[entry.existing_object_id]
                freshness = freshness_provider(obj.object_id) if freshness_provider else None
                existing_serialized = Member1MobileAdapter._serialize_mobile_object(
                    obj, freshness
                )
            items_out.append(
                {
                    "temp_id": entry.temp_id,
                    "change_type": entry.change_type,
                    "detected_label": entry.detected_label,
                    "confidence": entry.confidence,
                    "bbox": entry.bbox.model_dump() if entry.bbox else None,
                    "existing_object": existing_serialized,
                    "suggested_location_id": entry.suggested_location_id,
                    "suggested_location_path": entry.suggested_location_path,
                    "note": entry.note,
                }
            )

        return {
            "comparison_id": report.comparison_id,
            "location_id": report.location_id,
            "location_path": report.location_path,
            "previous_image_url": report.previous_image_url,
            "new_image_url": report.new_image_url or "",
            "previous_scan_at": (
                format_iso_utc(report.previous_scan_at) if report.previous_scan_at else None
            ),
            "compared_at": format_iso_utc(report.compared_at),
            "summary": report.summary.model_dump(),
            "items": items_out,
        }

    @staticmethod
    def to_mobile_recommendations(
        *,
        recommendations: list[ObjectRecommendation],
        inventory: dict[str, InventoryItemSnapshot],
        freshness_provider: Callable[[str], FreshnessReport] | None = None,
    ) -> list[dict[str, Any]]:
        """Format ObjectRecommendations to match `mobile/src/types/api.ts::ObjectAssociation[]`."""
        out: list[dict[str, Any]] = []
        for idx, rec in enumerate(recommendations, start=1):
            rel_item = inventory.get(rec.related_object_id)
            if rel_item is None:
                continue
            freshness = freshness_provider(rel_item.object_id) if freshness_provider else None
            # Map historical co-location to Member 1/2 AssociationType union safely
            mobile_assoc_type = (
                "co_located"
                if rec.association_type.value == "historically_co_located"
                else rec.association_type.value
            )
            out.append(
                {
                    "id": f"assoc-{rec.source_object_id}-{rec.related_object_id}-{idx}",
                    "source_object_id": rec.source_object_id,
                    "source_object_name": rec.source_object_name,
                    "related_object_id": rec.related_object_id,
                    "related_object": Member1MobileAdapter._serialize_mobile_object(
                        rel_item, freshness
                    ),
                    "association_type": mobile_assoc_type,
                    "strength_score": rec.strength_score,
                    "co_location_count": (
                        rec.evidence.current_co_location_count
                        + rec.evidence.historical_co_location_count
                    ),
                    "co_search_count": rec.evidence.co_search_count,
                    "reason": rec.reason,
                }
            )
        return out
