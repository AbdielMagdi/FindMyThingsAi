"""ML Service Protocols (Contract with Member 3 - AI/ML Engineer).

Member 3 plugs concrete implementations (YOLO, CLIP, Sentence Transformers,
FAISS, EasyOCR, Whisper/STT) into MLRegistry without altering backend REST routes.
"""
from typing import Any, Protocol


class ObjectDetectorProtocol(Protocol):
    model_name: str

    def detect(self, image_bytes: bytes) -> dict[str, Any]: ...


class ImageEmbedderProtocol(Protocol):
    model_name: str

    def embed_image(self, image_bytes: bytes) -> list[float]: ...

    def embed_text_for_image(self, text: str) -> list[float]: ...


class TextEmbedderProtocol(Protocol):
    model_name: str

    def embed_text(self, text: str) -> list[float]: ...


class VectorSearchProtocol(Protocol):
    def search_by_image_vector(
        self, household_id: str, vector: list[float], top_k: int = 10
    ) -> list[tuple[str, float]]: ...

    def search_by_text_vector(
        self, household_id: str, vector: list[float], top_k: int = 10
    ) -> list[tuple[str, float]]: ...


class OCRProcessorProtocol(Protocol):
    def extract_text(self, image_bytes: bytes, redact_sensitive: bool = True) -> dict[str, Any]: ...


class SpeechToTextProtocol(Protocol):
    def transcribe(self, audio_bytes: bytes, filename: str) -> str: ...
