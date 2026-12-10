"""Task 5: Decoupled Voice Search Service.

Converts spoken audio into text via a pluggable STTProvider, cleans natural
language query phrasing, extracts search intent/keywords, and prepares a
SemanticSearchPayload for Member 3's semantic retrieval engine.

Speech recognition is strictly decoupled from semantic search so Member 3's
Sentence Transformers / FAISS retriever can be plugged in without rewriting
any voice processing logic.
"""
from __future__ import annotations

import re
import time
from typing import Callable, Protocol, runtime_checkable

from ..schemas import (
    ObjectRecommendation,
    SemanticSearchPayload,
    VoiceSearchResponse,
    VoiceSearchResultItem,
    VoiceTranscriptionResult,
)
from ..utils.text_utils import extract_keywords, normalize_text
from .providers import STTProvider, STTUnavailableError

# Leading conversational prefixes stripped when preparing a clean semantic query
_CONVERSATIONAL_PREFIXES = (
    r"^(?:um+|uh+|hey|hi|hello|okay|ok|please|findmythings)\b[\s,]*",
    r"^(?:can you|could you|please|i need to|i want to|help me)\s+",
    r"^(?:where is|where are|where did i keep|where did i put|where did i leave|"
    r"where did we keep|where did we put|where have i kept|find me|find|locate|"
    r"search for|look for|show me)\s+",
    r"^(?:my|our|the|a|an)\s+",
)

_DOCUMENT_KEYWORDS = frozenset(
    {
        "warranty",
        "bill",
        "bills",
        "receipt",
        "receipts",
        "invoice",
        "document",
        "documents",
        "manual",
        "certificate",
        "label",
        "passport",
        "contract",
    }
)

_LOCATION_LIST_PATTERNS = (
    r"^what(?:'s| is) (?:in|inside|on)\s+",
    r"^list (?:items|objects|everything) (?:in|inside|on)\s+",
)


@runtime_checkable
class SemanticSearchEngineProtocol(Protocol):
    """Decoupled interface implemented by Member 3's semantic retriever (or a mock)."""

    def search(self, payload: SemanticSearchPayload) -> list[VoiceSearchResultItem]: ...


def clean_voice_query(transcript: str) -> str:
    """Normalize a spoken transcript into a concise semantic search query."""
    text = normalize_text(transcript)
    # Strip trailing punctuation and politeness suffixes
    text = re.sub(r"[?!.,;]+$", "", text).strip()
    text = re.sub(r"\b(?:please|thanks|thank you)$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"[?!.,;]+$", "", text).strip()
    # Iteratively strip conversational lead-ins
    prev = None
    while text and text != prev:
        prev = text
        for pattern in _CONVERSATIONAL_PREFIXES:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()
    return text or normalize_text(transcript)


def classify_voice_intent(
    raw_transcript: str,
    keywords: list[str],
) -> tuple[str, bool]:
    """Classify the user's spoken intent and whether to restrict to OCR documents."""
    lower = normalize_text(raw_transcript)
    for pat in _LOCATION_LIST_PATTERNS:
        if re.search(pat, lower):
            return "list_location", False

    if any(kw in _DOCUMENT_KEYWORDS for kw in keywords):
        return "find_document", True

    if any(
        cue in lower
        for cue in ("where", "find", "locate", "keep", "kept", "put", "left", "search")
    ):
        return "locate_object", False

    return "general_search", False


class VoiceSearchService:
    """Handles speech-to-text, query preparation, and decoupled search delegation."""

    def __init__(self, stt_provider: STTProvider | None = None) -> None:
        self.stt_provider = stt_provider

    def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: str = "en",
    ) -> VoiceTranscriptionResult:
        """Transcribe voice audio into normalized text and intent metadata."""
        if self.stt_provider is None:
            raise STTUnavailableError(
                "No Speech-to-Text provider is configured. Attach an STTProvider "
                "(e.g., FasterWhisperSTTProvider) or pass a fallback transcript."
            )
        start = time.perf_counter()
        raw_text, confidence = self.stt_provider.transcribe(
            audio_bytes=audio_bytes,
            filename=filename,
            language=language,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if not raw_text or not raw_text.strip():
            raise ValueError("Speech-to-text returned an empty transcript.")

        return self.process_transcript(
            transcript=raw_text,
            provider_name=self.stt_provider.provider_name,
            confidence=confidence,
            language=language,
            duration_ms=elapsed_ms,
        )

    def process_transcript(
        self,
        *,
        transcript: str,
        provider_name: str = "client-transcript",
        confidence: float | None = None,
        language: str = "en",
        duration_ms: float = 0.0,
    ) -> VoiceTranscriptionResult:
        """Process a raw text transcript into a structured VoiceTranscriptionResult."""
        raw_clean = " ".join(transcript.strip().split())
        if not raw_clean:
            raise ValueError("Transcript cannot be empty.")

        normalized = clean_voice_query(raw_clean)
        keywords = extract_keywords(normalized or raw_clean, remove_stopwords=True)
        intent, _docs_only = classify_voice_intent(raw_clean, keywords)

        return VoiceTranscriptionResult(
            raw_transcript=raw_clean,
            normalized_query=normalized,
            extracted_keywords=keywords,
            intent=intent,  # type: ignore[arg-type]
            confidence=confidence,
            provider_name=provider_name,
            language=language,
            duration_ms=duration_ms,
        )

    def prepare_semantic_payload(
        self,
        *,
        household_id: str,
        transcription: VoiceTranscriptionResult,
        top_k: int = 10,
    ) -> SemanticSearchPayload:
        """Build the standardized JSON payload expected by Member 3's semantic search."""
        return SemanticSearchPayload(
            household_id=household_id,
            query_type="voice",
            raw_transcript=transcription.raw_transcript,
            semantic_query=transcription.normalized_query,
            keywords=transcription.extracted_keywords,
            documents_only=transcription.intent == "find_document",
            top_k=max(1, min(50, top_k)),
        )

    def execute_voice_search(
        self,
        *,
        household_id: str,
        search_engine: SemanticSearchEngineProtocol
        | Callable[[SemanticSearchPayload], list[VoiceSearchResultItem]],
        audio_bytes: bytes | None = None,
        filename: str = "voice.wav",
        fallback_transcript: str | None = None,
        language: str = "en",
        top_k: int = 10,
        recommendation_provider: Callable[[str], list[ObjectRecommendation]] | None = None,
    ) -> VoiceSearchResponse:
        """Run end-to-end voice query -> semantic search -> optional related recommendations."""
        if audio_bytes is not None:
            transcription = self.transcribe_audio(
                audio_bytes=audio_bytes,
                filename=filename,
                language=language,
            )
        elif fallback_transcript and fallback_transcript.strip():
            transcription = self.process_transcript(
                transcript=fallback_transcript,
                language=language,
            )
        else:
            raise ValueError("Provide either 'audio_bytes' or 'fallback_transcript'.")

        payload = self.prepare_semantic_payload(
            household_id=household_id,
            transcription=transcription,
            top_k=top_k,
        )

        if isinstance(search_engine, SemanticSearchEngineProtocol):
            results = search_engine.search(payload)
        else:
            results = search_engine(payload)

        recommendations: list[ObjectRecommendation] = []
        if recommendation_provider is not None and results:
            recommendations = recommendation_provider(results[0].object_id)

        return VoiceSearchResponse(
            transcription=transcription,
            search_payload=payload,
            total_results=len(results),
            results=results,
            recommendations=recommendations,
        )
