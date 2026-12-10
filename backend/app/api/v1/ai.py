"""AI, Multimodal Search, OCR, and Embedding endpoints (Backend + Member 3 ML contract)."""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access, get_current_user
from app.core.exceptions import BadRequestError, ServiceUnavailableError
from app.database.session import get_db
from app.ml.intelligence_bridge import process_voice_transcript
from app.ml.registry import ml_registry
from app.ml.search.faiss_store import FAISSVectorStore
from app.ml.service import MLApplicationService
from app.models.enums import HouseholdRole, SearchQueryType
from app.models.user import User
from app.schemas.ai import (
    DetectionResponseOut,
    EmbeddingResponseOut,
    OCRResultOut,
    SearchResponseOut,
    TextEmbeddingRequest,
    TextSearchRequest,
)
from app.services.search_service import SearchService

router = APIRouter(prefix="/ai", tags=["AI & Multimodal Search"])


@router.post(
    "/search/text",
    response_model=SearchResponseOut,
    summary="Search household inventory by natural language / keywords / OCR text",
)
def search_by_text(
    payload: TextSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponseOut:
    return SearchService(db).search_text(user=current_user, payload=payload)


@router.post(
    "/search/voice",
    response_model=SearchResponseOut,
    summary="Search household inventory by voice audio (Member 3 STT) or client transcript",
)
async def search_by_voice(
    household_id: str = Form(...),
    transcript: str | None = Form(default=None),
    audio: UploadFile | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponseOut:
    ensure_household_access(db, household_id, current_user, HouseholdRole.VIEWER)

    resolved_text = (transcript or "").strip()
    if not resolved_text:
        if audio is None:
            raise BadRequestError("Provide either an 'audio' recording or a 'transcript'.")
        audio_bytes = await audio.read()
        if ml_registry.stt is None:
            raise ServiceUnavailableError(
                "Speech-to-text model (Member 3) is not loaded on this server. "
                "Provide a transcript or attach an STT provider."
            )
        resolved_text = ml_registry.stt.transcribe(audio_bytes, audio.filename or "voice.m4a").strip()
        if not resolved_text:
            raise BadRequestError("Could not transcribe speech from audio.")

    normalized_query, docs_only = process_voice_transcript(resolved_text)
    effective_query = normalized_query or resolved_text

    return SearchService(db).search_text(
        user=current_user,
        payload=TextSearchRequest(
            household_id=household_id,
            query=effective_query,
            documents_only=docs_only,
        ),
        query_type_override=SearchQueryType.VOICE,
        transcribed_text=resolved_text,
    )


@router.post(
    "/search/image",
    response_model=SearchResponseOut,
    summary="Search household inventory by reference photo (CLIP + FAISS)",
)
async def search_by_image(
    household_id: str = Form(...),
    file: UploadFile = File(...),
    top_k: int = Form(default=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponseOut:
    image_bytes = await file.read()
    return MLApplicationService(db).search_by_image(
        user=current_user,
        household_id=household_id,
        image_bytes=image_bytes,
        top_k=max(1, min(50, top_k)),
    )


@router.post(
    "/search/text-to-image",
    response_model=SearchResponseOut,
    summary="Cross-modal text-to-image semantic retrieval (CLIP text encoder + FAISS image index)",
)
def search_text_to_image(
    payload: TextSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponseOut:
    return MLApplicationService(db).search_text_to_image(
        user=current_user,
        household_id=payload.household_id,
        query=payload.query,
    )


@router.post(
    "/detect",
    response_model=DetectionResponseOut,
    summary="Detect multiple objects in an uploaded photo (YOLO + crop extraction + optional EasyOCR)",
)
async def detect_objects(
    file: UploadFile = File(...),
    household_id: str | None = Form(default=None),
    run_ocr: bool = Form(default=False),
    redact_sensitive: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DetectionResponseOut:
    image_bytes = await file.read()
    return MLApplicationService(db).detect_objects(
        user=current_user,
        image_bytes=image_bytes,
        content_type=file.content_type,
        filename=file.filename,
        household_id=household_id,
        run_ocr=run_ocr,
        redact_sensitive=redact_sensitive,
    )


@router.post(
    "/ocr",
    response_model=OCRResultOut,
    summary="Extract text from documents/labels with optional sensitive PII redaction (EasyOCR)",
)
async def extract_ocr(
    file: UploadFile = File(...),
    redact_sensitive: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
) -> OCRResultOut:
    image_bytes = await file.read()
    return MLApplicationService().extract_ocr(
        image_bytes=image_bytes,
        redact_sensitive=redact_sensitive,
    )


@router.post(
    "/index/sync",
    summary="Synchronize / rebuild persistent FAISS text & image vectors for a household",
)
def sync_vector_index(
    household_id: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return MLApplicationService(db).sync_household_index(
        user=current_user,
        household_id=household_id,
    )


@router.get(
    "/index/stats",
    summary="Inspect persistent FAISS index statistics (vector counts, dimensions, persistence)",
)
def get_vector_index_stats(
    current_user: User = Depends(get_current_user),
) -> dict:
    store = ml_registry.vector_search
    if not isinstance(store, FAISSVectorStore):
        raise ServiceUnavailableError("FAISS vector store (Member 3) is not loaded.")
    return store.stats()


@router.post(
    "/embeddings/image",
    response_model=EmbeddingResponseOut,
    summary="Generate CLIP image embedding vector (requires Member 3 CLIP module)",
)
async def generate_image_embedding(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> EmbeddingResponseOut:
    image_bytes = await file.read()
    if ml_registry.image_embedder is None:
        raise ServiceUnavailableError("CLIP image embedding model (Member 3) is not loaded.")
    vec = ml_registry.image_embedder.embed_image(image_bytes)
    return EmbeddingResponseOut(
        model_name=ml_registry.image_embedder.model_name,
        dimensions=len(vec),
        embedding=vec,
    )


@router.post(
    "/embeddings/text",
    response_model=EmbeddingResponseOut,
    summary="Generate Sentence Transformers text embedding (requires Member 3 module)",
)
def generate_text_embedding(
    payload: TextEmbeddingRequest,
    current_user: User = Depends(get_current_user),
) -> EmbeddingResponseOut:
    if ml_registry.text_embedder is None:
        raise ServiceUnavailableError("Sentence Transformers model (Member 3) is not loaded.")
    vec = ml_registry.text_embedder.embed_text(payload.text)
    return EmbeddingResponseOut(
        model_name=ml_registry.text_embedder.model_name,
        dimensions=len(vec),
        embedding=vec,
    )
