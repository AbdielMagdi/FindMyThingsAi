"""EasyOCR document text extraction and privacy redaction modules."""
from app.ml.ocr.easyocr_extractor import EasyOCRExtractor, extract_document_text
from app.ml.ocr.redaction import classify_document_type, redact_sensitive_text

__all__ = [
    "EasyOCRExtractor",
    "classify_document_type",
    "extract_document_text",
    "redact_sensitive_text",
]
