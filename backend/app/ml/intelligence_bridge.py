"""Clean integration bridge connecting Member 4 (`intelligence/`) with Member 2 & Member 3.

Resolves the monorepo root safely so `intelligence.app.*` can be imported
without colliding with `backend/app`, while degrading gracefully if the backend
is deployed standalone without the sibling `intelligence/` directory.
"""
from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path
import sys
from typing import Any

from app.ml.interfaces import SpeechToTextProtocol

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _ensure_monorepo_on_path() -> bool:
    intelligence_dir = _REPO_ROOT / "intelligence"
    if not intelligence_dir.is_dir():
        return False
    repo_str = str(_REPO_ROOT)
    if repo_str not in sys.path:
        sys.path.append(repo_str)
    return True


def is_member4_available() -> bool:
    """Return True when the sibling Member 4 `intelligence` package is importable."""
    if not _ensure_monorepo_on_path():
        return False
    try:
        import intelligence.app.freshness  # noqa: F401
        import intelligence.app.voice  # noqa: F401

        return True
    except Exception as exc:  # pragma: no cover
        logger.warning("Member 4 intelligence package unavailable: %s", exc)
        return False


def load_member4_stt_provider(language: str = "en") -> SpeechToTextProtocol | None:
    """Instantiate the best available pretrained Member 4 STT provider, or None."""
    if not _ensure_monorepo_on_path():
        return None
    try:
        from intelligence.app.voice.providers import (
            BackendSpeechToTextAdapter,
            create_best_available_stt_provider,
        )

        provider = create_best_available_stt_provider()
        if provider is None:
            return None
        return BackendSpeechToTextAdapter(provider=provider, language=language)
    except Exception as exc:
        logger.warning("Could not initialize Member 4 STT provider: %s", exc)
        return None


def process_voice_transcript(raw_transcript: str) -> tuple[str, bool]:
    """Normalize a spoken transcript and detect document-search intent via Member 4.

    Returns `(normalized_query, documents_only)`. Falls back to raw transcript if
    Member 4 is absent.
    """
    cleaned_raw = " ".join(raw_transcript.strip().split())
    if not cleaned_raw:
        return "", False

    if not _ensure_monorepo_on_path():
        return cleaned_raw, False

    try:
        from intelligence.app.voice.service import VoiceSearchService

        parsed = VoiceSearchService().process_transcript(transcript=cleaned_raw)
        return parsed.normalized_query or cleaned_raw, parsed.intent == "find_document"
    except Exception as exc:
        logger.warning("Member 4 voice normalization fallback: %s", exc)
        return cleaned_raw, False


def evaluate_member4_freshness(
    *,
    object_id: str,
    last_confirmed_at: datetime,
    latest_observation_at: datetime | None,
    newer_location_image_exists: bool,
    redetected_in_newer_photo: bool,
    missing_in_latest_scan: bool,
    user_reported_moved: bool,
    reported_moved_by: str | None,
    recent_days: int,
    needs_verification_days: int,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Run Member 4's configurable `LocationFreshnessEngine` and return Member 2 dict shape."""
    if not _ensure_monorepo_on_path():
        return None
    try:
        from intelligence.app.freshness.config import FreshnessConfig
        from intelligence.app.freshness.engine import LocationFreshnessEngine
        from intelligence.app.schemas import FreshnessInput
        from intelligence.app.services.integration_adapters import Member2BackendAdapter

        cfg = FreshnessConfig(
            recently_verified_max_days=recent_days,
            needs_verification_max_days=needs_verification_days,
        )
        engine = LocationFreshnessEngine(config=cfg)
        report = engine.evaluate(
            FreshnessInput(
                object_id=object_id,
                last_confirmed_at=last_confirmed_at,
                latest_observation_at=latest_observation_at,
                newer_location_image_exists=newer_location_image_exists,
                redetected_in_newer_photo=redetected_in_newer_photo,
                missing_in_latest_scan=missing_in_latest_scan,
                user_reported_moved=user_reported_moved,
                reported_moved_by=reported_moved_by,
            ),
            now=now,
        )
        return Member2BackendAdapter.to_backend_freshness_report(report)
    except Exception as exc:
        logger.warning("Member 4 freshness delegation fallback: %s", exc)
        return None
