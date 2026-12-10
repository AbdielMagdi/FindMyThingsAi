"""Unit tests for Task 5: Decoupled Voice Search & Speech-to-Text."""
from __future__ import annotations

import pytest

from app.voice import (
    BackendSpeechToTextAdapter,
    MockSTTProvider,
    STTUnavailableError,
    VoiceSearchService,
)
from app.voice.service import clean_voice_query


def test_clean_voice_query_strips_natural_language_fillers() -> None:
    assert clean_voice_query("Um, hey, where is my USB-C charger?") == "usb-c charger"
    assert (
        clean_voice_query("Find my black scientific calculator please.")
        == "black scientific calculator"
    )
    assert clean_voice_query("Where did I keep my headphones?") == "headphones"
    assert clean_voice_query("Find the small screwdriver") == "small screwdriver"


def test_voice_search_end_to_end_across_sample_queries(
    sample_hub,
    sample_voice_payload,
    sample_search_engine,
) -> None:
    hub, _meta = sample_hub
    hh_id = sample_voice_payload["household_id"]

    for case in sample_voice_payload["queries"]:
        resp = hub.voice_search(
            household_id=hh_id,
            search_engine=sample_search_engine,
            audio_bytes=b"fake-wav-bytes",
            filename=case["filename"],
        )
        assert resp.transcription.raw_transcript == case["transcript"]
        assert resp.transcription.normalized_query == case["expected_normalized"]
        assert resp.transcription.intent == case["expected_intent"]
        assert resp.total_results >= 1
        assert resp.results[0].object_id == case["expected_top_object_id"]
        assert resp.results[0].freshness is not None


def test_voice_service_is_decoupled_from_search_engine() -> None:
    stt = MockSTTProvider()
    voice_service = VoiceSearchService(stt_provider=stt)
    captured_payloads = []

    def custom_member3_stub(payload):
        captured_payloads.append(payload)
        return []

    resp = voice_service.execute_voice_search(
        household_id="hh-custom",
        search_engine=custom_member3_stub,
        audio_bytes=b"MOCK_AUDIO:Where is my warranty card for the laptop?",
        filename="custom.wav",
    )

    assert len(captured_payloads) == 1
    assert captured_payloads[0].semantic_query == "warranty card for the laptop"
    assert captured_payloads[0].documents_only is True
    assert resp.transcription.intent == "find_document"


def test_missing_stt_provider_raises_unavailable_instead_of_faking() -> None:
    service = VoiceSearchService(stt_provider=None)
    with pytest.raises(STTUnavailableError):
        service.transcribe_audio(audio_bytes=b"1234", filename="clip.m4a")


def test_backend_stt_adapter_matches_member2_protocol() -> None:
    provider = MockSTTProvider(transcript_map={"note.m4a": "Where is my mouse?"})
    adapter = BackendSpeechToTextAdapter(provider)
    assert adapter.transcribe(b"raw-audio", "note.m4a") == "Where is my mouse?"
