"""FastAPI-compatible ML Service layer connecting Member 3 CV/ML modules to Backend & Storage."""
from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.core.exceptions import BadRequestError, NotFoundError, ServiceUnavailableError
from app.ml.comparison.change_detector import PriorObjectSnapshot, VisualChangeDetector
from app.ml.detection.crop_utils import extract_crop_bytes, load_pil_image
from app.ml.embeddings.text_embedder import build_object_semantic_text
from app.ml.registry import ml_registry
from app.ml.search.faiss_store import FAISSVectorStore
from app.models.enums import HouseholdRole, SearchQueryType
from app.models.intelligence import SearchEvent
from app.models.inventory import InventoryObject
from app.models.user import User
from app.repositories.intelligence_repo import IntelligenceRepository
from app.repositories.location_repo import LocationRepository
from app.repositories.object_repo import ObjectRepository
from app.schemas.ai import (
    DetectedObjectCandidateOut,
    DetectionResponseOut,
    OCRResultOut,
    SearchResponseOut,
    SearchResultItemOut,
)
from app.schemas.intelligence import (
    ComparisonItemOut,
    ComparisonReportOut,
    ComparisonSummary,
)
from app.schemas.object import BoundingBox
from app.services.association_service import AssociationService
from app.services.freshness_service import FreshnessService
from app.services.location_service import LocationService
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)


def _try_index_object_vectors(
    *,
    obj: InventoryObject,
    location_path: str,
    image_bytes: bytes | None = None,
    image_id: str | None = None,
) -> dict[str, bool]:
    """Best-effort synchronization of an object's text & image vectors into FAISS.

    Never raises if ML models are unloaded or disabled.
    """
    status = {"text_indexed": False, "image_indexed": False}
    store = ml_registry.vector_search
    if not isinstance(store, FAISSVectorStore):
        return status

    if obj.is_archived:
        try:
            store.remove_object(obj.id)
        except Exception as exc:
            logger.warning("Failed to remove archived object %s from FAISS: %s", obj.id, exc)
        return status

    if ml_registry.text_embedder is not None:
        try:
            doc_text = build_object_semantic_text(
                name=obj.name,
                category=obj.category,
                description=obj.description,
                color=obj.color,
                brand=obj.brand,
                tags=obj.tags,
                location_path=location_path,
                ocr_extracted_text=obj.ocr_extracted_text,
            )
            text_vec = ml_registry.text_embedder.embed_text(doc_text)
            store.upsert_text_vector(
                object_id=obj.id,
                household_id=obj.household_id,
                vector=text_vec,
                extra={"name": obj.name, "category": obj.category},
            )
            status["text_indexed"] = True
        except Exception as exc:
            logger.warning("Failed to index text embedding for object %s: %s", obj.id, exc)

    if image_bytes is not None and ml_registry.image_embedder is not None:
        try:
            img_vec = ml_registry.image_embedder.embed_image(image_bytes)
            store.upsert_image_vector(
                object_id=obj.id,
                household_id=obj.household_id,
                vector=img_vec,
                image_id=image_id,
                extra={"name": obj.name, "category": obj.category},
            )
            status["image_indexed"] = True
        except Exception as exc:
            logger.warning("Failed to index CLIP image embedding for object %s: %s", obj.id, exc)

    return status


def remove_object_from_vector_index(object_id: str) -> None:
    """Best-effort removal of all vectors associated with `object_id` from FAISS."""
    store = ml_registry.vector_search
    if not isinstance(store, FAISSVectorStore):
        return
    try:
        store.remove_object(object_id)
    except Exception as exc:
        logger.warning("Failed to remove object %s from FAISS: %s", object_id, exc)


class MLApplicationService:
    """FastAPI-compatible service functions bridging Member 3 ML modules with DB & Storage."""

    def __init__(self, db: Session | None = None) -> None:
        self.db = db
        self.storage = StorageService()
        self.freshness_service = FreshnessService()
        if db is not None:
            self.objects = ObjectRepository(db)
            self.locations = LocationRepository(db)
            self.intel = IntelligenceRepository(db)
            self.location_service = LocationService(db)
            self.association_service = AssociationService(db)

    def detect_objects(
        self,
        *,
        user: User,
        image_bytes: bytes,
        content_type: str | None,
        filename: str | None,
        household_id: str | None = None,
        run_ocr: bool = False,
        redact_sensitive: bool = True,
    ) -> DetectionResponseOut:
        """Upload scan photo, run YOLO detection + crop extraction, and optional EasyOCR."""
        if household_id is not None and self.db is not None:
            cleaned_hh_id = household_id.strip()
            if not cleaned_hh_id:
                raise BadRequestError("household_id cannot be empty.")
            ensure_household_access(self.db, cleaned_hh_id, user, HouseholdRole.MEMBER)
            household_id = cleaned_hh_id

        if ml_registry.detector is None:
            raise ServiceUnavailableError(
                "YOLO object detection module (Member 3) is not loaded on this server. "
                "Use manual object registration or attach Member 3's YOLO service."
            )

        ct, ext = self.storage.validate_image(image_bytes, content_type, filename)
        scope_id = household_id or f"user-{user.id}"
        scan_path = self.storage.build_scan_image_path(
            household_id=scope_id, folder="detections", ext=ext
        )
        stored_scan = self.storage.upload_image(
            data=image_bytes, storage_path=scan_path, content_type=ct
        )

        try:
            raw_result = ml_registry.detector.detect(image_bytes)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        pil_image = load_pil_image(image_bytes)
        candidates: list[DetectedObjectCandidateOut] = []
        for det in raw_result.get("detections", []):
            bbox_dict = det["bbox"]
            cropped_url: str | None = None
            try:
                crop_bytes = extract_crop_bytes(pil_image, bbox_dict, padding_ratio=0.04)
                crop_path = self.storage.build_scan_image_path(
                    household_id=scope_id, folder="crops", ext=".jpg"
                )
                stored_crop = self.storage.upload_image(
                    data=crop_bytes, storage_path=crop_path, content_type="image/jpeg"
                )
                cropped_url = stored_crop.image_url
            except Exception as exc:
                logger.warning("Crop extraction/upload skipped for %s: %s", det.get("detection_id"), exc)

            candidates.append(
                DetectedObjectCandidateOut(
                    detection_id=str(det["detection_id"]),
                    label=str(det["label"]),
                    category=str(det.get("category", "Other")),
                    confidence=float(det["confidence"]),
                    bbox=BoundingBox(**bbox_dict),
                    cropped_image_url=cropped_url,
                )
            )

        ocr_preview: OCRResultOut | None = None
        if run_ocr and ml_registry.ocr is not None:
            ocr_raw = ml_registry.ocr.extract_text(image_bytes, redact_sensitive=redact_sensitive)
            ocr_preview = OCRResultOut(
                extracted_text=str(ocr_raw.get("extracted_text", "")),
                redacted_sensitive_fields=list(ocr_raw.get("redacted_sensitive_fields", [])),
                confidence=float(ocr_raw.get("confidence", 0.0)),
                document_type=ocr_raw.get("document_type", "other"),
            )

        return DetectionResponseOut(
            image_id=uuid.uuid4().hex,
            uploaded_image_url=stored_scan.image_url,
            image_width=int(raw_result.get("image_width", pil_image.width)),
            image_height=int(raw_result.get("image_height", pil_image.height)),
            model_name=str(raw_result.get("model_name", ml_registry.detector.model_name)),
            inference_time_ms=float(raw_result.get("inference_time_ms", 0.0)),
            detections=candidates,
            ocr_preview=ocr_preview,
        )

    def extract_ocr(
        self,
        *,
        image_bytes: bytes,
        redact_sensitive: bool = True,
    ) -> OCRResultOut:
        """Run EasyOCR document text extraction with optional sensitive PII redaction."""
        if ml_registry.ocr is None:
            raise ServiceUnavailableError(
                "EasyOCR module (Member 3) is not loaded on this server."
            )
        try:
            raw = ml_registry.ocr.extract_text(image_bytes, redact_sensitive=redact_sensitive)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        return OCRResultOut(
            extracted_text=str(raw.get("extracted_text", "")),
            redacted_sensitive_fields=list(raw.get("redacted_sensitive_fields", [])),
            confidence=float(raw.get("confidence", 0.0)),
            document_type=raw.get("document_type", "other"),
        )

    def search_by_image(
        self,
        *,
        user: User,
        household_id: str,
        image_bytes: bytes,
        top_k: int = 10,
    ) -> SearchResponseOut:
        """Image-to-image retrieval via CLIP embeddings + persistent FAISS index."""
        assert self.db is not None
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)

        if ml_registry.image_embedder is None or ml_registry.vector_search is None:
            raise ServiceUnavailableError(
                "Image similarity search requires CLIP and FAISS modules (Member 3), "
                "which are not currently loaded. No fabricated visual search results were returned."
            )

        try:
            query_vec = ml_registry.image_embedder.embed_image(image_bytes)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        hits = ml_registry.vector_search.search_by_image_vector(
            household_id, query_vec, top_k=top_k
        )
        return self._materialize_vector_search_response(
            user=user,
            household_id=household_id,
            hits=hits,
            query_type=SearchQueryType.IMAGE,
            query_text="[Image Similarity Search]",
            match_type="visual",
        )

    def search_text_to_image(
        self,
        *,
        user: User,
        household_id: str,
        query: str,
        top_k: int = 10,
    ) -> SearchResponseOut:
        """Cross-modal text-to-image retrieval via CLIP text encoder + FAISS image index."""
        assert self.db is not None
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)

        embedder = ml_registry.image_embedder
        if embedder is None or ml_registry.vector_search is None:
            raise ServiceUnavailableError(
                "Text-to-image semantic search requires CLIP and FAISS modules (Member 3), "
                "which are not currently loaded."
            )
        if not hasattr(embedder, "embed_text_for_image"):
            raise ServiceUnavailableError(
                "Loaded image embedder does not support cross-modal text-to-image encoding."
            )

        try:
            text_vec = embedder.embed_text_for_image(query)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        hits = ml_registry.vector_search.search_by_image_vector(
            household_id, text_vec, top_k=top_k
        )
        return self._materialize_vector_search_response(
            user=user,
            household_id=household_id,
            hits=hits,
            query_type=SearchQueryType.TEXT,
            query_text=query,
            match_type="semantic",
        )

    def _materialize_vector_search_response(
        self,
        *,
        user: User,
        household_id: str,
        hits: list[tuple[str, float]],
        query_type: SearchQueryType,
        query_text: str,
        match_type: str,
    ) -> SearchResponseOut:
        assert self.db is not None
        path_map = self.location_service.build_path_map(household_id)
        results: list[SearchResultItemOut] = []

        for obj_id, score in hits:
            obj = self.objects.get_in_household(household_id, obj_id)
            if obj is None or obj.is_archived:
                continue
            loc_path = path_map.get(obj.location_id, "Unknown Location")
            results.append(
                SearchResultItemOut(
                    object=self.freshness_service.serialize_object(obj, loc_path),
                    relevance_score=round(max(0.0, min(1.0, float(score))), 4),
                    match_type=match_type,  # type: ignore[arg-type]
                    matched_snippet=obj.description[:140] if obj.description else None,
                )
            )

        top_obj = results[0].object if results else None
        event = self.intel.create_search_event(
            SearchEvent(
                household_id=household_id,
                user_id=user.id,
                query_type=query_type.value,
                query_text=query_text.strip(),
                result_count=len(results),
                top_object_id=top_obj.id if top_obj else None,
                top_object_name=top_obj.name if top_obj else None,
            )
        )

        recommendations = []
        if top_obj is not None:
            self.association_service.record_co_search_session(
                household_id=household_id,
                user_id=user.id,
                matched_object_id=top_obj.id,
            )
            assoc_rows = self.intel.list_associations_for_object(
                household_id, top_obj.id, limit=5
            )
            recommendations = self.association_service.serialize_associations(
                household_id, assoc_rows
            )

        self.db.commit()
        return SearchResponseOut(
            query_type=query_type,
            query_text=query_text,
            transcribed_text=None,
            total_results=len(results),
            search_event_id=event.id,
            results=results,
            recommendations=recommendations,
        )

    def compare_storage_location(
        self,
        *,
        user: User,
        household_id: str,
        location_id: str,
        image_bytes: bytes,
        content_type: str | None,
        filename: str | None,
    ) -> ComparisonReportOut:
        """Compare a new storage-area photo against registered objects at `location_id`."""
        assert self.db is not None
        ensure_household_access(self.db, household_id, user, HouseholdRole.MEMBER)
        location = self.locations.get_in_household(household_id, location_id)
        if location is None:
            raise NotFoundError("Storage location not found in this household.")

        if ml_registry.detector is None:
            raise ServiceUnavailableError(
                "Visual inventory comparison requires the YOLO object detection module (Member 3), "
                "which is not loaded on this server. No fabricated comparison report was generated."
            )

        ct, ext = self.storage.validate_image(image_bytes, content_type, filename)
        scan_path = self.storage.build_scan_image_path(
            household_id=household_id, folder="comparisons", ext=ext
        )
        stored_new = self.storage.upload_image(
            data=image_bytes, storage_path=scan_path, content_type=ct
        )

        previous_image_url = location.image_url
        previous_scan_at = location.last_scanned_at

        path_map = self.location_service.build_path_map(household_id)
        location_path = path_map.get(location.id, location.name)

        all_household_objs = self.objects.list_filtered(
            household_id=household_id, include_archived=False
        )
        obj_by_id: dict[str, InventoryObject] = {o.id: o for o in all_household_objs}

        prior_snapshots: list[PriorObjectSnapshot] = []
        other_snapshots: dict[str, PriorObjectSnapshot] = {}

        for obj in all_household_objs:
            primary_bbox = None
            for img in obj.images:
                if isinstance(img.bbox, dict):
                    primary_bbox = img.bbox
                    if img.is_primary:
                        break
            snap = PriorObjectSnapshot(
                object_id=obj.id,
                name=obj.name,
                category=obj.category,
                tags=list(obj.tags or []),
                location_id=obj.location_id,
                location_path=path_map.get(obj.location_id, "Unknown Location"),
                bbox=primary_bbox,
            )
            if obj.location_id == location.id:
                prior_snapshots.append(snap)
            else:
                other_snapshots[obj.id] = snap

        vector_store = (
            ml_registry.vector_search
            if isinstance(ml_registry.vector_search, FAISSVectorStore)
            else None
        )
        comparator = VisualChangeDetector(
            detector=ml_registry.detector,  # type: ignore[arg-type]
            clip_embedder=ml_registry.image_embedder,  # type: ignore[arg-type]
            text_embedder=ml_registry.text_embedder,  # type: ignore[arg-type]
            vector_store=vector_store,
        )

        try:
            raw_report = comparator.compare_image_against_objects(
                new_image=image_bytes,
                location_id=location.id,
                location_path=location_path,
                prior_objects=prior_snapshots,
                household_id=household_id,
                other_household_objects=other_snapshots,
            )
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        now = datetime.now(timezone.utc)
        location.image_url = stored_new.image_url
        location.last_scanned_at = now
        self.locations.save(location)
        self.db.commit()

        items_out: list[ComparisonItemOut] = []
        for raw_item in raw_report["items"]:
            existing_obj_out = None
            existing_id = raw_item.get("existing_object_id")
            if existing_id and existing_id in obj_by_id:
                orm_obj = obj_by_id[existing_id]
                existing_obj_out = self.freshness_service.serialize_object(
                    orm_obj, path_map.get(orm_obj.location_id, "Unknown Location")
                )
            bbox_raw = raw_item.get("bbox")
            items_out.append(
                ComparisonItemOut(
                    temp_id=str(raw_item["temp_id"]),
                    change_type=raw_item["change_type"],
                    detected_label=raw_item.get("detected_label"),
                    confidence=raw_item.get("confidence"),
                    bbox=BoundingBox(**bbox_raw) if isinstance(bbox_raw, dict) else None,
                    existing_object=existing_obj_out,
                    suggested_location_id=raw_item.get("suggested_location_id"),
                    suggested_location_path=raw_item.get("suggested_location_path"),
                    note=str(raw_item["note"]),
                )
            )

        return ComparisonReportOut(
            comparison_id=str(raw_report["comparison_id"]),
            location_id=location.id,
            location_path=location_path,
            previous_image_url=previous_image_url,
            new_image_url=stored_new.image_url,
            previous_scan_at=previous_scan_at,
            compared_at=now,
            summary=ComparisonSummary(**raw_report["summary"]),
            items=items_out,
        )

    def sync_household_index(
        self,
        *,
        user: User,
        household_id: str,
    ) -> dict[str, Any]:
        """Rebuild/synchronize FAISS text & image embeddings for all active objects in a household."""
        assert self.db is not None
        ensure_household_access(self.db, household_id, user, HouseholdRole.MEMBER)

        store = ml_registry.vector_search
        if not isinstance(store, FAISSVectorStore):
            raise ServiceUnavailableError("FAISS vector store (Member 3) is not loaded.")

        active_objs = self.objects.list_filtered(household_id=household_id, include_archived=False)
        path_map = self.location_service.build_path_map(household_id)
        local_root = Path(self.storage.settings.LOCAL_STORAGE_DIR).resolve()

        text_indexed = 0
        image_indexed = 0

        for obj in active_objs:
            loc_path = path_map.get(obj.location_id, "Unknown Location")
            # Try loading primary local image bytes if available on disk
            img_bytes: bytes | None = None
            img_id: str | None = None
            for img in obj.images:
                if img.storage_path and not img.storage_path.startswith("external://"):
                    candidate = (local_root / img.storage_path).resolve()
                    if str(candidate).startswith(str(local_root)) and candidate.is_file():
                        img_bytes = candidate.read_bytes()
                        img_id = img.id
                        break

            res = _try_index_object_vectors(
                obj=obj,
                location_path=loc_path,
                image_bytes=img_bytes,
                image_id=img_id,
            )
            if res["text_indexed"]:
                text_indexed += 1
            if res["image_indexed"]:
                image_indexed += 1

        store.save_all()
        return {
            "household_id": household_id,
            "objects_scanned": len(active_objs),
            "text_vectors_indexed": text_indexed,
            "image_vectors_indexed": image_indexed,
            "index_stats": store.stats(),
        }
