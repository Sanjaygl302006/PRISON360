"""Multilingual contextual sentiment analyzer with negation polarity & uncertainty calibration."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple

POSITIVE_LEXICON = {
    "happy", "glad", "joy", "good", "great", "fine", "calm", "hopeful", "hope",
    "relieved", "excited", "grateful", "thank", "thanks", "love", "peace",
    "better", "well", "wonderful", "nice", "safe", "blessed",
    # Kannada
    "ಸಂತೋಷ", "ಸಂತೋಷವಾಗಿದೆ", "ಖುಷಿ", "ಚೆನ್ನಾಗಿದೆ", "ಧನ್ಯವಾದ", "ನೆಮ್ಮದಿ",
    # Hindi
    "खुश", "अच्छा", "बढ़िया", "शुक्रिया", "धन्यवाद", "उम्मीद", "शांति",
    # Tamil
    "மகிழ்ச்சி", "மகிழ்ச்சியாக", "நல்லது", "நன்றி",
    # Telugu
    "సంతోషం", "సంతోషంగా", "బాగుంది", "ధన్యవాదాలు",
    # Malayalam
    "സന്തോഷം", "സന്തോഷമുണ്ട്", "നല്ലത്", "നന്ദി",
}

NEGATIVE_LEXICON = {
    "sad", "angry", "mad", "worried", "worry", "afraid", "scared", "fear",
    "frustrated", "upset", "disappointed", "tired", "exhausted", "lonely",
    "stressed", "stress", "pain", "hurt", "hate", "trouble", "bad", "terrible",
    "awful", "cry", "crying", "sick", "ill", "anxious", "nervous",
    # Kannada
    "ದುಃಖ", "ಬೇಸರ", "ಕೋಪ", "ಭಯ", "ಚಿಂತೆ", "ಸುಸ್ತು", "ಕಷ್ಟ", "ನೋವು",
    # Hindi
    "उदास", "दुखी", "गुस्सा", "चिंता", "डर", "थका", "परेशान", "तकलीफ", "दर्द",
    # Tamil
    "சோகம்", "கோபம்", "கவலை", "பயம்", "கஷ்டம்",
    # Telugu
    "బాధ", "కోపం", "భయం", "కష్టం",
    # Malayalam
    "സങ്കടം", "ദേഷ്യം", "ഭയം", "വേദന",
}


@dataclass
class SentimentResult:
    sentiment: str  # POSITIVE | NEGATIVE | NEUTRAL | MIXED | UNCERTAIN
    confidence: float
    matched_spans: List[str] = field(default_factory=list)
    explanation: str = ""
    uncertainty_reason: str = ""


def analyze_sentiment(text: str, *, negation_detected: bool, negation_tokens: List[str]) -> SentimentResult:
    cleaned = (text or "").strip()
    if len(cleaned) < 3:
        return SentimentResult(
            sentiment="UNCERTAIN",
            confidence=0.25,
            explanation="Text is too short for reliable sentiment classification.",
            uncertainty_reason="INSUFFICIENT_TEXT_LENGTH",
        )

    tokens = re.findall(r"[\w'\u0900-\u0D7F]+", cleaned.lower())
    pos_hits: List[str] = []
    neg_hits: List[str] = []

    for idx, tok in enumerate(tokens):
        window = tokens[max(0, idx - 3) : idx]
        local_negated = any(w in negation_tokens for w in window)
        if tok in POSITIVE_LEXICON:
            if local_negated:
                neg_hits.append(f"negated:{tok}")
            else:
                pos_hits.append(tok)
        elif tok in NEGATIVE_LEXICON:
            if local_negated:
                # e.g., "not angry", "don't want trouble", "do not hate" -> neutralizes negative cue
                pos_hits.append(f"negated:{tok}")
            else:
                neg_hits.append(tok)

    if not pos_hits and not neg_hits:
        if len(tokens) <= 2:
            return SentimentResult(
                sentiment="UNCERTAIN",
                confidence=0.35,
                explanation="Short utterance without clear sentiment indicators.",
                uncertainty_reason="LOW_SIGNAL_UTTERANCE",
            )
        return SentimentResult(
            sentiment="NEUTRAL",
            confidence=0.72,
            explanation="Neutral conversational statement without strong positive or negative cues.",
        )

    # Purely negated negative statements like "I am not angry" / "I do not hate anyone"
    non_negated_pos = [p for p in pos_hits if not p.startswith("negated:")]
    negated_neg = [p for p in pos_hits if p.startswith("negated:")]
    if negated_neg and not non_negated_pos and not neg_hits:
        return SentimentResult(
            sentiment="NEUTRAL",
            confidence=0.76,
            matched_spans=negated_neg,
            explanation=f"Negated negative expression ({', '.join(negated_neg)}) interpreted as non-hostile neutral statement.",
        )

    if pos_hits and neg_hits:
        return SentimentResult(
            sentiment="MIXED",
            confidence=0.68,
            matched_spans=pos_hits + neg_hits,
            explanation="Statement contains both positive and negative emotional cues.",
        )

    if pos_hits:
        conf = min(0.94, 0.72 + 0.06 * len(pos_hits))
        return SentimentResult(
            sentiment="POSITIVE",
            confidence=round(conf, 3),
            matched_spans=pos_hits,
            explanation=f"Positive conversational cues detected: {', '.join(pos_hits)}.",
        )

    conf = min(0.93, 0.72 + 0.06 * len(neg_hits))
    return SentimentResult(
        sentiment="NEGATIVE",
        confidence=round(conf, 3),
        matched_spans=neg_hits,
        explanation=f"Ordinary negative emotional cues detected: {', '.join(neg_hits)} (not a security indicator).",
    )
