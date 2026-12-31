"""Normal conversational language and everyday emotional vocabulary detector."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

NORMAL_EMOTIONAL_WORDS = {
    "happy", "sad", "angry", "worried", "afraid", "scared", "excited",
    "frustrated", "upset", "disappointed", "confused", "tired", "calm",
    "hopeful", "lonely", "stressed", "relieved", "surprised", "fine",
    "good", "great", "okay", "alright", "miss", "missing", "thank",
    "thanks", "sorry", "please", "hope", "family", "mother", "father",
    "brother", "sister", "children", "waiting", "sleep", "food", "health",
    # Kannada
    "ಸಂತೋಷ", "ಖುಷಿ", "ದುಃಖ", "ಬೇಸರ", "ಕೋಪ", "ಭಯ", "ಚಿಂತೆ", "ಸುಸ್ತು", "ಕ್ಷಮಿಸಿ", "ಧನ್ಯವಾದ",
    # Hindi
    "खुश", "उदास", "दुखी", "गुस्सा", "चिंता", "डर", "थका", "परेशान", "माफ़", "धन्यवाद", "शुक्रिया",
    # Tamil
    "மகிழ்ச்சி", "சோகம்", "கோபம்", "கவலை", "பயம்", "நன்றி",
    # Telugu
    "సంతోషం", "బాధ", "కోపం", "భయం", "ధన్యవాదాలు",
    # Malayalam
    "സന്തോഷം", "സങ്കടം", "ദേഷ്യം", "ഭയം", "നന്ദി",
}


@dataclass
class NormalLanguageResult:
    normal_language: bool = True
    matched_normal_cues: List[str] = field(default_factory=list)
    context_category: str = "NORMAL_CONVERSATION"


def detect_normal_language(text: str, *, is_complaint: bool = False, is_family: bool = False) -> NormalLanguageResult:
    lowered = (text or "").strip().lower()
    tokens = re.findall(r"[\w'\u0900-\u0D7F]+", lowered)
    matched = [t for t in tokens if t in NORMAL_EMOTIONAL_WORDS]

    ctx = "NORMAL_CONVERSATION"
    if is_family:
        ctx = "PERSONAL_CONCERN"
    elif is_complaint:
        ctx = "EVERYDAY_COMPLAINT"

    return NormalLanguageResult(
        normal_language=True,
        matched_normal_cues=matched,
        context_category=ctx,
    )
