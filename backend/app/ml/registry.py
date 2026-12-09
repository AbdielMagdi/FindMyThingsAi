"""Runtime registry tracking which Member 3 ML modules are loaded.

Strictly obeys Development Rules #5, #7, and #17:
Never returns fabricated AI detections or fake embeddings when a model is absent.
"""
from dataclasses import dataclass

from app.ml.interfaces import (
    ImageEmbedderProtocol,
    ObjectDetectorProtocol,
    OCRProcessorProtocol,
    SpeechToTextProtocol,
    TextEmbedderProtocol,
    VectorSearchProtocol,
)
from app.schemas.ai import ModelsLoadedStatus


@dataclass
class MLRegistry:
    detector: ObjectDetectorProtocol | None = None
    image_embedder: ImageEmbedderProtocol | None = None
    text_embedder: TextEmbedderProtocol | None = None
    vector_search: VectorSearchProtocol | None = None
    ocr: OCRProcessorProtocol | None = None
    stt: SpeechToTextProtocol | None = None

    def status(self) -> ModelsLoadedStatus:
        return ModelsLoadedStatus(
            yolo=self.detector is not None,
            clip=self.image_embedder is not None,
            sentence_transformers=self.text_embedder is not None,
            faiss=self.vector_search is not None,
            easyocr=self.ocr is not None,
            stt=self.stt is not None,
        )


ml_registry = MLRegistry()
