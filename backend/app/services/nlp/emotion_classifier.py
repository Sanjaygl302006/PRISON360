"""Contextual emotion recognition (transcript interpretation only, never psychological profiling)."""

from __future__ import annotations

import re
from typing import Dict, List

EMOTION_LEXICONS: Dict[str, set[str]] = {
    "HAPPINESS": {"happy", "glad", "joy", "excited", "ಸಂತೋಷ", "ಸಂತೋಷವಾಗಿದೆ", "ಖುಷಿ", "खुश", "மகிழ்ச்சி", "மகிழ்ச்சியாக", "సంతోషం", "సంతోషంగా", "സന്തോഷം", "സന്തോഷമുണ്ട്"},
    "SADNESS": {"sad", "upset", "lonely", "cry", "crying", "ದುಃಖ", "ಬೇಸರ", "उदास", "दुखी", "சோகம்", "బాధ", "സങ്കടം"},
    "ANGER": {"angry", "mad", "furious", "ಕೋಪ", "गुस्सा", "கோபம்", "కోపం", "ദേഷ്യം"},
    "FEAR": {"afraid", "scared", "fear", "ಭಯ", "डर", "பயம்", "భయం", "ഭയം"},
    "WORRY": {"worried", "worry", "anxious", "stressed", "ಚಿಂತೆ", "चिंता", "परेशान", "கவலை"},
    "FRUSTRATION": {"frustrated", "tired", "exhausted", "waiting", "ಸುಸ್ತು", "थका"},
    "DISAPPOINTMENT": {"disappointed", "let down"},
    "CONFUSION": {"confused", "understand", "unclear"},
    "RELIEF": {"relieved", "calm", "better", "ನೆಮ್ಮದಿ", "शांति"},
    "HOPE": {"hopeful", "hope", "उम्मीद"},
    "SURPRISE": {"surprised", "shocked"},
}


def classify_emotions(text: str, *, negation_detected: bool, negation_tokens: List[str]) -> List[Dict[str, object]]:
    cleaned = (text or "").strip()
    if len(cleaned) < 3:
        return [{"label": "UNCERTAIN", "confidence": 0.25, "explanation": "Text too short to infer emotion."}]

    tokens = re.findall(r"[\w'\u0900-\u0D7F]+", cleaned.lower())
    results: List[Dict[str, object]] = []

    for emotion, vocab in EMOTION_LEXICONS.items():
        for idx, tok in enumerate(tokens):
            if tok in vocab:
                window = tokens[max(0, idx - 3) : idx]
                if any(w in negation_tokens for w in window):
                    continue
                results.append(
                    {
                        "label": emotion,
                        "confidence": 0.78,
                        "explanation": f"Transcript contains conversational cue '{tok}'.",
                    }
                )
                break

    if not results:
        return [
            {
                "label": "NEUTRAL",
                "confidence": 0.7,
                "explanation": "No strong emotional cue detected in transcript text.",
            }
        ]
    return results
