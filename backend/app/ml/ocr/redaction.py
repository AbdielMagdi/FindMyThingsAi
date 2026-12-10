"""Sensitive field redaction and document type classification for EasyOCR (Member 3)."""
from __future__ import annotations

import re
from typing import Literal

DocumentType = Literal["bill", "warranty", "label", "receipt", "other"]

# Ordered from most specific to most general to prevent partial overlaps
SENSITIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "credit_card",
        re.compile(r"\b(?:\d[\s-]*?){13,19}\b"),
    ),
    (
        "ssn",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "phone",
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}\b"),
    ),
    (
        "bank_account",
        re.compile(
            r"(?i)\b(?:account|acct|a/c|iban|routing)\s*(?:no\.?|number|#|:)?\s*[:#-]?\s*[A-Z0-9-]{6,24}\b"
        ),
    ),
    (
        "pin_or_cvv",
        re.compile(r"(?i)\b(?:cvv|cvc|pin|passcode|otp)\s*[:#-]?\s*\d{3,6}\b"),
    ),
    (
        "national_id",
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),  # e.g. PAN format
    ),
]

DOCUMENT_KEYWORDS: dict[DocumentType, tuple[str, ...]] = {
    "warranty": (
        "warranty",
        "guarantee",
        "serial number",
        "serial no",
        "s/n",
        "valid until",
        "coverage",
        "applecare",
        "service center",
        "limited warranty",
    ),
    "receipt": (
        "receipt",
        "subtotal",
        "grand total",
        "total paid",
        "cashier",
        "thank you for shopping",
        "change due",
        "pos",
        "store #",
    ),
    "bill": (
        "invoice",
        "bill",
        "amount due",
        "due date",
        "billing period",
        "statement",
        "electricity",
        "water bill",
        "internet bill",
        "tax invoice",
    ),
    "label": (
        "model:",
        "model no",
        "made in",
        "input:",
        "output:",
        "voltage",
        "ingredients",
        "net weight",
        "net wt",
        "batch",
        "exp date",
        "mfg date",
        "dosage",
    ),
    "other": (),
}


def redact_sensitive_text(text: str) -> tuple[str, list[str]]:
    """Redact sensitive PII/financial tokens and return `(redacted_text, field_names)`."""
    if not text:
        return "", []

    redacted = text
    found_fields: list[str] = []

    for field_name, pattern in SENSITIVE_PATTERNS:
        matches = list(pattern.finditer(redacted))
        if not matches:
            continue

        # Avoid false-positive credit card hits on pure dates or short numeric strings
        if field_name == "credit_card":
            valid = False
            for match in matches:
                digits = re.sub(r"\D", "", match.group(0))
                if 13 <= len(digits) <= 19:
                    valid = True
                    break
            if not valid:
                continue

            def _replace_cc(m: re.Match[str]) -> str:
                digits = re.sub(r"\D", "", m.group(0))
                if 13 <= len(digits) <= 19:
                    return "[REDACTED_CREDIT_CARD]"
                return m.group(0)

            new_text = pattern.sub(_replace_cc, redacted)
            if new_text != redacted:
                redacted = new_text
                found_fields.append(field_name)
        else:
            token = f"[REDACTED_{field_name.upper()}]"
            redacted = pattern.sub(token, redacted)
            found_fields.append(field_name)

    # Deduplicate preserving order
    unique_fields = list(dict.fromkeys(found_fields))
    return redacted, unique_fields


def classify_document_type(text: str) -> DocumentType:
    """Heuristically classify extracted OCR text into bill/warranty/label/receipt/other."""
    lower = (text or "").lower()
    if not lower.strip():
        return "other"

    scores: dict[DocumentType, int] = {
        "warranty": 0,
        "receipt": 0,
        "bill": 0,
        "label": 0,
        "other": 0,
    }
    for doc_type, keywords in DOCUMENT_KEYWORDS.items():
        for kw in keywords:
            if kw in lower:
                scores[doc_type] += 1

    best_type: DocumentType = "other"
    best_score = 0
    for doc_type in ("warranty", "receipt", "bill", "label"):
        if scores[doc_type] > best_score:
            best_score = scores[doc_type]
            best_type = doc_type
    return best_type
