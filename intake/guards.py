"""Retained-authority guard (NFR-06): AI-generated text must not give legal advice.

Prototype limitation: this is a keyword/pattern guard, not a full classifier.
"""
import re

from .errors import LegalAdviceBlocked

BLOCKED_PATTERNS = [
    r"\bliab(?:le|ility)\b", r"\bat fault\b", r"\bnegligen\w*", r"\bmalpractice\b",
    r"\byou (?:should|must|need to) (?:sue|file|settle|accept|reject)\b",
    r"\bwe (?:should|recommend) (?:sue|file|settle|accept|reject)\b",
    r"\b(?:strong|weak|winning|losing) case\b", r"\bsettlement (?:value|amount|range)\b",
    r"\blikely to (?:win|lose|succeed)\b", r"\bguarantee[sd]?\b",
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in BLOCKED_PATTERNS]


def assert_no_legal_advice(text: str) -> None:
    for pattern in _COMPILED:
        m = pattern.search(text)
        if m:
            raise LegalAdviceBlocked(
                f"Blocked: generated text contains legal-advice language ('{m.group(0)}'). "
                "Legal evaluation is reserved for the attorney."
            )
