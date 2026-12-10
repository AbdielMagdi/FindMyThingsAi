"""Search service: keyword/OCR DB retrieval, SearchEvent logging, and ML vector search hooks."""
import re

from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.models.enums import HouseholdRole, SearchQueryType
from app.models.intelligence import SearchEvent
from app.models.user import User
from app.ml.registry import ml_registry
from app.repositories.intelligence_repo import IntelligenceRepository
from app.repositories.object_repo import ObjectRepository
from app.schemas.ai import SearchResponseOut, SearchResultItemOut, TextSearchRequest
from app.schemas.intelligence import SearchEventOut
from app.services.association_service import AssociationService
from app.services.freshness_service import FreshnessService
from app.services.location_service import LocationService

STOP_WORDS = {
    "where",
    "is",
    "my",
    "the",
    "a",
    "an",
    "did",
    "i",
    "keep",
    "put",
    "find",
    "locate",
    "me",
    "are",
    "in",
    "on",
    "of",
    "for",
    "to",
}


def _tokenize(query: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    filtered = [t for t in tokens if t not in STOP_WORDS and len(t) > 1]
    return filtered or tokens


class SearchService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.objects = ObjectRepository(db)
        self.intel = IntelligenceRepository(db)
        self.location_service = LocationService(db)
        self.freshness_service = FreshnessService()
        self.association_service = AssociationService(db)

    def search_text(
        self,
        *,
        user: User,
        payload: TextSearchRequest,
        query_type_override: SearchQueryType | None = None,
        transcribed_text: str | None = None,
    ) -> SearchResponseOut:
        ensure_household_access(self.db, payload.household_id, user, HouseholdRole.VIEWER)

        query_type = query_type_override or (
            SearchQueryType.OCR if payload.documents_only else SearchQueryType.TEXT
        )
        candidates = self.objects.list_filtered(
            household_id=payload.household_id,
            include_archived=False,
            documents_only=payload.documents_only,
        )
        path_map = self.location_service.build_path_map(payload.household_id)
        tokens = _tokenize(payload.query)

        # Optional semantic boost if Member 3 registered Sentence Transformers and/or CLIP + FAISS
        semantic_scores: dict[str, float] = {}
        if ml_registry.text_embedder is not None and ml_registry.vector_search is not None:
            vec = ml_registry.text_embedder.embed_text(payload.query)
            for obj_id, sim in ml_registry.vector_search.search_by_text_vector(
                payload.household_id, vec, top_k=20
            ):
                semantic_scores[obj_id] = max(0.0, min(1.0, float(sim)))

        # Cross-modal CLIP text-to-image semantic boost (finds items visually even if text metadata is sparse)
        if (
            not payload.documents_only
            and ml_registry.image_embedder is not None
            and ml_registry.vector_search is not None
            and hasattr(ml_registry.image_embedder, "embed_text_for_image")
        ):
            try:
                clip_text_vec = ml_registry.image_embedder.embed_text_for_image(payload.query)
                for obj_id, raw_sim in ml_registry.vector_search.search_by_image_vector(
                    payload.household_id, clip_text_vec, top_k=15
                ):
                    if raw_sim >= 0.20:
                        calibrated = max(0.0, min(1.0, (float(raw_sim) - 0.16) / 0.24))
                        prev = semantic_scores.get(obj_id, 0.0)
                        semantic_scores[obj_id] = max(prev, round(calibrated, 4))
            except Exception:
                pass

        scored: list[SearchResultItemOut] = []
        for obj in candidates:
            loc_path = path_map.get(obj.location_id, "Unknown Location")
            name_l = obj.name.lower()
            cat_l = obj.category.lower()
            desc_l = (obj.description or "").lower()
            color_l = (obj.color or "").lower()
            brand_l = (obj.brand or "").lower()
            tags_l = " ".join(obj.tags or []).lower()
            ocr_l = (obj.ocr_extracted_text or "").lower()
            loc_l = loc_path.lower()

            kw_hits = 0.0
            ocr_hit = False
            for tok in tokens:
                if tok in name_l:
                    kw_hits += 1.0
                elif tok in tags_l or tok in brand_l or tok in color_l:
                    kw_hits += 0.8
                elif tok in cat_l or tok in desc_l or tok in loc_l:
                    kw_hits += 0.5
                if ocr_l and tok in ocr_l:
                    kw_hits += 0.9
                    ocr_hit = True

            kw_score = min(1.0, kw_hits / max(1, len(tokens))) if tokens else 0.0
            sem_score = semantic_scores.get(obj.id, 0.0)

            if kw_score == 0.0 and sem_score == 0.0:
                continue

            if kw_score > 0 and sem_score > 0:
                final_score = round(min(1.0, 0.55 * kw_score + 0.45 * sem_score), 3)
                match_type = "hybrid"
            elif sem_score > 0:
                final_score = round(sem_score, 3)
                match_type = "semantic"
            elif ocr_hit and payload.documents_only:
                final_score = round(kw_score, 3)
                match_type = "ocr"
            else:
                final_score = round(kw_score, 3)
                match_type = "ocr" if ocr_hit else "keyword"

            snippet = None
            if ocr_hit and obj.ocr_extracted_text:
                snippet = obj.ocr_extracted_text[:160]
            elif obj.description:
                snippet = obj.description[:140]

            scored.append(
                SearchResultItemOut(
                    object=self.freshness_service.serialize_object(obj, loc_path),
                    relevance_score=final_score,
                    match_type=match_type,  # type: ignore[arg-type]
                    matched_snippet=snippet,
                )
            )

        scored.sort(key=lambda item: item.relevance_score, reverse=True)
        top_obj = scored[0].object if scored else None

        # Log SearchEvent in PostgreSQL
        event = self.intel.create_search_event(
            SearchEvent(
                household_id=payload.household_id,
                user_id=user.id,
                query_type=query_type.value,
                query_text=payload.query.strip(),
                result_count=len(scored),
                top_object_id=top_obj.id if top_obj else None,
                top_object_name=top_obj.name if top_obj else None,
            )
        )

        recommendations = []
        if top_obj is not None:
            # Update co-search evidence with recently searched objects in this session
            self.association_service.record_co_search_session(
                household_id=payload.household_id,
                user_id=user.id,
                matched_object_id=top_obj.id,
            )
            assoc_rows = self.intel.list_associations_for_object(
                payload.household_id, top_obj.id, limit=5
            )
            recommendations = self.association_service.serialize_associations(
                payload.household_id, assoc_rows
            )

        self.db.commit()

        return SearchResponseOut(
            query_type=query_type,
            query_text=payload.query,
            transcribed_text=transcribed_text,
            total_results=len(scored),
            search_event_id=event.id,
            results=scored,
            recommendations=recommendations,
        )

    def list_search_events(self, user: User, household_id: str, limit: int = 25) -> list[SearchEventOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        rows = self.intel.list_search_events(household_id, limit=limit)
        return [
            SearchEventOut(
                id=ev.id,
                household_id=ev.household_id,
                user_id=ev.user_id or "",
                query_type=SearchQueryType(ev.query_type),
                query_text=ev.query_text,
                result_count=ev.result_count,
                top_object_id=ev.top_object_id,
                top_object_name=ev.top_object_name,
                created_at=ev.created_at,
            )
            for ev in rows
        ]
