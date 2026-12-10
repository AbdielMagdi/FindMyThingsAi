"""Task 5: Speech-to-Text Provider Abstraction & Pretrained Model Adapters.

Provides clean, swappable STT providers:
- FasterWhisperSTTProvider (local pretrained Whisper via faster-whisper)
- OpenAIWhisperSTTProvider (local pretrained Whisper via openai-whisper)
- SpeechRecognitionSTTProvider (SpeechRecognition library for WAV/PCM audio)
- MockSTTProvider (explicit opt-in adapter for unit tests and offline demos)
- BackendSpeechToTextAdapter (matches Member 2 `SpeechToTextProtocol`)

Strictly obeys Development Rules #5 and #7: if a real STT model/package is not
installed, providers raise `STTUnavailableError` instead of fabricating output.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
from typing import Protocol, runtime_checkable


class STTUnavailableError(RuntimeError):
    """Raised when a requested Speech-to-Text engine is not installed or loaded."""


@runtime_checkable
class STTProvider(Protocol):
    """Protocol implemented by all speech-to-text providers."""

    provider_name: str

    def is_available(self) -> bool: ...

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: str = "en",
    ) -> tuple[str, float | None]: ...


class FasterWhisperSTTProvider:
    """Pretrained local Whisper STT via `faster-whisper` (CPU/CUDA)."""

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.provider_name = f"faster-whisper:{model_size}"
        self._model = None

    def is_available(self) -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    def _get_model(self):
        if self._model is None:
            if not self.is_available():
                raise STTUnavailableError(
                    "faster-whisper is not installed. Install with: pip install faster-whisper"
                )
            from faster_whisper import WhisperModel  # type: ignore

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.m4a",
        language: str = "en",
    ) -> tuple[str, float | None]:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        model = self._get_model()
        suffix = Path(filename).suffix or ".wav"
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name
            segments, _info = model.transcribe(tmp_path, language=language, beam_size=3)
            texts: list[str] = []
            probs: list[float] = []
            for seg in segments:
                piece = seg.text.strip()
                if piece:
                    texts.append(piece)
                if hasattr(seg, "avg_logprob") and seg.avg_logprob is not None:
                    # Convert logprob in (-inf, 0] to a rough confidence in (0, 1]
                    import math

                    probs.append(max(0.0, min(1.0, math.exp(seg.avg_logprob))))
            transcript = " ".join(texts).strip()
            avg_conf = round(sum(probs) / len(probs), 4) if probs else None
            return transcript, avg_conf
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)


class OpenAIWhisperSTTProvider:
    """Pretrained local Whisper STT via `openai-whisper`."""

    def __init__(self, model_size: str = "base") -> None:
        self.model_size = model_size
        self.provider_name = f"openai-whisper:{model_size}"
        self._model = None

    def is_available(self) -> bool:
        return importlib.util.find_spec("whisper") is not None

    def _get_model(self):
        if self._model is None:
            if not self.is_available():
                raise STTUnavailableError(
                    "openai-whisper is not installed. Install with: pip install openai-whisper"
                )
            import whisper  # type: ignore

            self._model = whisper.load_model(self.model_size)
        return self._model

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.m4a",
        language: str = "en",
    ) -> tuple[str, float | None]:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        model = self._get_model()
        suffix = Path(filename).suffix or ".wav"
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name
            result = model.transcribe(tmp_path, language=language)
            transcript = str(result.get("text", "")).strip()
            return transcript, None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)


class SpeechRecognitionSTTProvider:
    """SpeechRecognition library adapter (supports WAV/AIFF/FLAC audio)."""

    def __init__(self, engine: str = "google") -> None:
        self.engine = engine
        self.provider_name = f"speech_recognition:{engine}"

    def is_available(self) -> bool:
        return importlib.util.find_spec("speech_recognition") is not None

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: str = "en",
    ) -> tuple[str, float | None]:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if not self.is_available():
            raise STTUnavailableError(
                "SpeechRecognition is not installed. Install with: pip install SpeechRecognition"
            )
        import io
        import speech_recognition as sr  # type: ignore

        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)

        if self.engine == "sphinx":
            text = recognizer.recognize_sphinx(audio)
        else:
            text = recognizer.recognize_google(audio, language=language)
        return str(text).strip(), None


class MockSTTProvider:
    """Explicit opt-in STT adapter for unit testing and offline mock demonstrations.

    Maps filenames or UTF-8 audio payload markers to caller-supplied transcripts
    without embedding hardcoded domain fixtures in production code.
    """

    def __init__(
        self,
        transcript_map: dict[str, str] | None = None,
        default_confidence: float = 0.94,
    ) -> None:
        self.provider_name = "mock-stt"
        self.transcript_map = dict(transcript_map or {})
        self.default_confidence = default_confidence

    def is_available(self) -> bool:
        return True

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: str = "en",
    ) -> tuple[str, float | None]:
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if filename in self.transcript_map:
            return self.transcript_map[filename], self.default_confidence
        # Allow synthetic test bytes prefixed with "MOCK_AUDIO:" for deterministic testing
        if audio_bytes.startswith(b"MOCK_AUDIO:"):
            decoded = audio_bytes[len(b"MOCK_AUDIO:") :].decode("utf-8", errors="ignore").strip()
            return decoded, self.default_confidence
        raise STTUnavailableError(
            f"MockSTTProvider has no mapped transcript for filename '{filename}'."
        )


class BackendSpeechToTextAdapter:
    """Adapter conforming strictly to Member 2's `app.ml.interfaces.SpeechToTextProtocol`.

    Allows Member 2's FastAPI backend to plug Member 4's STT engine directly into
    `ml_registry.stt = BackendSpeechToTextAdapter(provider)`.
    """

    def __init__(self, provider: STTProvider, language: str = "en") -> None:
        self.provider = provider
        self.language = language

    def transcribe(self, audio_bytes: bytes, filename: str) -> str:
        text, _confidence = self.provider.transcribe(
            audio_bytes=audio_bytes,
            filename=filename,
            language=self.language,
        )
        return text


def create_best_available_stt_provider() -> STTProvider | None:
    """Return the first genuinely installed pretrained STT provider, or None."""
    candidates: list[STTProvider] = [
        FasterWhisperSTTProvider(),
        OpenAIWhisperSTTProvider(),
        SpeechRecognitionSTTProvider(),
    ]
    for provider in candidates:
        if provider.is_available():
            return provider
    return None
