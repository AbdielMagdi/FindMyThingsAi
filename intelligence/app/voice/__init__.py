"""Task 5: Voice Search & Speech-to-Text package."""
from .providers import (
    BackendSpeechToTextAdapter,
    FasterWhisperSTTProvider,
    MockSTTProvider,
    OpenAIWhisperSTTProvider,
    SpeechRecognitionSTTProvider,
    STTProvider,
    STTUnavailableError,
    create_best_available_stt_provider,
)
from .service import SemanticSearchEngineProtocol, VoiceSearchService

__all__ = [
    "BackendSpeechToTextAdapter",
    "FasterWhisperSTTProvider",
    "MockSTTProvider",
    "OpenAIWhisperSTTProvider",
    "STTProvider",
    "STTUnavailableError",
    "SemanticSearchEngineProtocol",
    "SpeechRecognitionSTTProvider",
    "VoiceSearchService",
    "create_best_available_stt_provider",
]
