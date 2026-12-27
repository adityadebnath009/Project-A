from __future__ import annotations

import re

from pr_intelligence.schemas.review import GuidelineCheck, RawGuidelineCheck

_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}")
_MIN_FALLBACK_TOKENS = 4
_TOKEN_OVERLAP_THRESHOLD = 0.7


def _normalize_text(text: str) -> str:
    return " ".join(text.split()).lower()


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def is_quote_grounded(quote: str, doc_content: str) -> bool:
    """Return True if quote appears verbatim (whitespace/case-normalized) or strongly overlaps."""
    norm_quote = _normalize_text(quote)
    if not norm_quote:
        return False

    norm_doc = _normalize_text(doc_content)
    if not norm_doc:
        return False

    if norm_quote in norm_doc:
        return True

    quote_tokens = _tokenize(norm_quote)
    if len(quote_tokens) < _MIN_FALLBACK_TOKENS:
        return False

    doc_tokens = _tokenize(norm_doc)
    overlap = len(quote_tokens & doc_tokens) / len(quote_tokens)
    return overlap >= _TOKEN_OVERLAP_THRESHOLD


def verify_guideline_checks(
    raw_checks: list[RawGuidelineCheck],
    doc_content: str,
) -> tuple[list[GuidelineCheck], int]:
    """Keep only guideline checks whose quote is grounded in the fetched contributing doc."""
    verified: list[GuidelineCheck] = []
    dropped = 0

    for raw in raw_checks:
        if not is_quote_grounded(raw.guideline_quote, doc_content):
            dropped += 1
            continue

        verified.append(GuidelineCheck(**raw.model_dump(), verified=True))

    return verified, dropped
