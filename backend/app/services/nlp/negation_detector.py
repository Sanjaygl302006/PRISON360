"""Multilingual negation, question, conditional, and scope detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

ENGLISH_NEGATIONS = {
    "not", "no", "never", "none", "nothing", "neither", "nowhere", "hardly",
    "scarcely", "barely", "don't", "dont", "doesn't", "doesnt", "didn't",
    "didnt", "won't", "wont", "can't", "cant", "cannot", "isn't", "isnt",
    "aren't", "arent", "wasn't", "wasnt", "weren't", "werent", "haven't",
    "wouldn't", "shouldn't", "couldn't",
}

MULTILINGUAL_NEGATIONS = {
    # Kannada / romanised Kannada
    "ಇಲ್ಲ", "ಅಲ್ಲ", "ಬೇಡ", "illa", "alla", "beda",
    # Hindi / romanised Hindi
    "नहीं", "नही", "मत", "ना", "nahi", "nahin", "mat",
    # Tamil
    "இல்லை", "வேண்டாம்", "illai", "vendaam",
    # Telugu
    "లేదు", "కాదు", "వద్దు", "ledu", "kaadu",
    # Malayalam
    "ഇല്ല", "അല്ല", "വേണ്ട", "illa",
}

ALL_NEGATIONS = ENGLISH_NEGATIONS | MULTILINGUAL_NEGATIONS

QUESTION_STARTERS = (
    "what ", "why ", "how ", "when ", "where ", "who ", "can ", "could ",
    "would ", "will ", "do ", "does ", "did ", "is ", "are ", "am ",
    "क्या ", "क्यों ", "कैसे ", "कब ", "ಕನ್ನಡ", "ಏಕೆ", "ಹೇಗೆ", "ಯಾವಾಗ", "என்ன", "ஏன்", "ఎందుకు", "എന്തുകൊണ്ട്",
)


@dataclass
class NegationResult:
    negation_detected: bool = False
    negation_tokens: List[str] = field(default_factory=list)
    is_question: bool = False
    is_conditional: bool = False


def detect_negation_and_clause_type(text: str) -> NegationResult:
    lowered = (text or "").strip().lower()
    if not lowered:
        return NegationResult()

    tokens = re.findall(r"[\w'\u0900-\u0D7F]+", lowered)
    matched = [t for t in tokens if t in ALL_NEGATIONS]
    is_question = lowered.endswith("?") or lowered.startswith(QUESTION_STARTERS)
    is_conditional = any(
        m in lowered
        for m in ("what if ", "if someone", "if i ", "suppose ", "अगर ", "ಒಂದು ವೇಳೆ", "ஒருவேளை", "ఒకవేళ")
    )
    return NegationResult(
        negation_detected=len(matched) > 0,
        negation_tokens=matched,
        is_question=is_question,
        is_conditional=is_conditional,
    )
