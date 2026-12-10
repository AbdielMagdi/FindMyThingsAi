"""Text normalization, lexical matching, and vector similarity helpers."""
from __future__ import annotations

import math
import re
from typing import Iterable, Sequence

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Lightweight household synonym groups to improve detection-to-inventory matching
_SYNONYM_GROUPS: tuple[set[str], ...] = (
    {"laptop", "notebook", "macbook", "computer", "ultrabook"},
    {"charger", "adapter", "powerbrick", "cable", "cord"},
    {"phone", "cellphone", "smartphone", "mobile", "iphone"},
    {"headphones", "earphones", "earbuds", "headset", "airpods"},
    {"cup", "mug", "tumbler", "coffee"},
    {"bag", "backpack", "handbag", "satchel", "sleeve", "case"},
    {"screwdriver", "driver", "tool", "wrench", "pliers"},
    {"calculator", "calc", "scientific"},
    {"mouse", "trackpad", "pointer"},
    {"book", "notebook", "manual", "binder", "folder"},
    {"keys", "keychain", "fob"},
    {"bottle", "flask", "thermos"},
    {"glasses", "spectacles", "sunglasses", "eyewear"},
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "my",
        "our",
        "your",
        "is",
        "are",
        "was",
        "were",
        "where",
        "find",
        "locate",
        "search",
        "show",
        "me",
        "did",
        "i",
        "we",
        "keep",
        "kept",
        "put",
        "leave",
        "left",
        "stored",
        "store",
        "for",
        "of",
        "in",
        "on",
        "at",
        "to",
        "can",
        "you",
        "please",
        "hey",
        "um",
        "uh",
        "like",
        "just",
        "get",
        "looking",
        "look",
        "need",
        "want",
    }
)


def normalize_text(text: str) -> str:
    """Lowercase and collapse whitespace."""
    return " ".join(text.strip().lower().split())


def extract_keywords(text: str, remove_stopwords: bool = True) -> list[str]:
    """Tokenize text into alphanumeric lowercase terms."""
    tokens = _TOKEN_RE.findall(text.lower())
    if not remove_stopwords:
        return tokens
    return [tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1]


def expand_synonyms(terms: Iterable[str]) -> set[str]:
    """Expand a set of terms with known household object synonyms."""
    base = {t.lower().strip() for t in terms if t and t.strip()}
    expanded = set(base)
    for token in base:
        for group in _SYNONYM_GROUPS:
            if token in group:
                expanded.update(group)
    return expanded


def label_similarity(
    detected_label: str,
    candidate_name: str,
    candidate_tags: Sequence[str] = (),
    detected_category: str | None = None,
    candidate_category: str | None = None,
) -> float:
    """Compute a synonym-aware lexical similarity score in [0.0, 1.0]."""
    det_norm = normalize_text(detected_label)
    cand_norm = normalize_text(candidate_name)
    if not det_norm or not cand_norm:
        return 0.0

    if det_norm == cand_norm:
        return 1.0
    if det_norm in cand_norm or cand_norm in det_norm:
        return 0.92

    det_tokens = set(extract_keywords(det_norm, remove_stopwords=False))
    cand_tokens = set(extract_keywords(cand_norm, remove_stopwords=False))
    for tag in candidate_tags:
        cand_tokens.update(extract_keywords(tag, remove_stopwords=False))

    if not det_tokens or not cand_tokens:
        return 0.0

    direct_overlap = det_tokens & cand_tokens
    if direct_overlap:
        jaccard = len(direct_overlap) / len(det_tokens | cand_tokens)
        return round(min(0.90, 0.58 + 0.35 * jaccard), 4)

    syn_det = expand_synonyms(det_tokens)
    syn_cand = expand_synonyms(cand_tokens)
    syn_overlap = syn_det & syn_cand
    if syn_overlap:
        # Synonym match is strong but slightly lower than direct token match
        return 0.72

    if (
        detected_category
        and candidate_category
        and normalize_text(detected_category) == normalize_text(candidate_category)
        and normalize_text(detected_category) != "other"
    ):
        return 0.25

    return 0.0


def cosine_similarity(
    vec_a: Sequence[float] | None,
    vec_b: Sequence[float] | None,
) -> float | None:
    """Compute cosine similarity clamped to [0.0, 1.0], or None if unavailable."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return None
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    norm_b = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return None
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))
