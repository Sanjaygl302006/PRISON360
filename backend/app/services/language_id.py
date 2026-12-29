"""Segment-level multilingual language identification.

Supports Kannada (kn), Hindi (hi), English (en), and mixed-language segments
(kn-en, hi-en, kn-hi-en) via Unicode script distribution and romanised lexical
cues. Returns 'und' (Undetermined) when there is insufficient signal rather
than fabricating a language classification.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict

LANGUAGE_LABELS: Dict[str, str] = {
    "en": "English",
    "kn": "Kannada (ಕನ್ನಡ)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "kn-en": "Mixed Kannada–English",
    "hi-en": "Mixed Hindi–English",
    "kn-hi": "Mixed Kannada–Hindi",
    "kn-hi-en": "Mixed Kannada–Hindi–English",
    "und": "Undetermined",
}

# Small, high-precision romanised cue lexicons for code-mixed prison booth speech
ROMANISED_KANNADA_CUES = {
    "nannu", "nanu", "neenu", "ninu", "avaru", "avanu", "avalu", "illa", "hudu",
    "howdu", "beda", "banni", "hogi", "maadu", "madu", "heli", "helu", "yelli",
    "elli", "yaake", "yake", "enna", "namma", "nimma", "kottu", "togo", "beku",
    "hogu", "baa", "kelo", "gottu", "gottilla", "nodona", "kalisi", "taru",
    "saar", "anna", "akka", "magane", "manege", "jothe", "matadu", "kodu",
}

ROMANISED_HINDI_CUES = {
    "main", "mein", "nahi", "nahin", "kya", "hai", "hain", "tum", "aap", "mera",
    "mere", "tera", "uska", "karna", "karo", "bolo", "batao", "bhai", "yaar",
    "lekin", "kal", "aaj", "yahan", "wahan", "kaise", "kyun", "bahut", "thoda",
    "paise", "ghar", "milna", "jao", "aao", "dekh", "sun", "suno", "mat", "tha",
}

COMMON_ENGLISH_CUES = {
    "the", "and", "you", "that", "will", "this", "with", "from", "have", "what",
    "when", "where", "call", "tomorrow", "today", "please", "tell", "send",
    "bring", "meet", "need", "help", "money", "family", "lawyer", "court",
    "guard", "block", "gate", "phone", "visit", "time", "morning", "evening",
}


@dataclass
class LanguageResult:
    code: str
    label: str
    confidence: float
    script_breakdown: Dict[str, float]


def identify_segment_language(text: str) -> LanguageResult:
    """Identify language(s) present in a single transcript segment."""
    cleaned = (text or "").strip()
    if len(cleaned) < 2:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.0, {})

    kn_chars = 0
    hi_chars = 0
    ta_chars = 0
    latin_chars = 0

    for ch in cleaned:
        cp = ord(ch)
        if 0x0C80 <= cp <= 0x0CFF:
            kn_chars += 1
        elif 0x0900 <= cp <= 0x097F:
            hi_chars += 1
        elif 0x0B80 <= cp <= 0x0BFF:
            ta_chars += 1
        elif ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
            latin_chars += 1

    total_alpha = kn_chars + hi_chars + ta_chars + latin_chars
    if total_alpha == 0:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.0, {})

    if ta_chars > 0 and (ta_chars / total_alpha) >= 0.20:
        return LanguageResult("ta", LANGUAGE_LABELS["ta"], 0.88, {"tamil_script": round(ta_chars / total_alpha, 3)})

    script_breakdown = {
        "kannada_script": round(kn_chars / total_alpha, 3),
        "devanagari_script": round(hi_chars / total_alpha, 3),
        "latin_script": round(latin_chars / total_alpha, 3),
    }

    tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    kn_roman_hits = sum(1 for t in tokens if t in ROMANISED_KANNADA_CUES)
    hi_roman_hits = sum(1 for t in tokens if t in ROMANISED_HINDI_CUES)
    en_hits = sum(1 for t in tokens if t in COMMON_ENGLISH_CUES)

    has_kn = script_breakdown["kannada_script"] >= 0.12 or kn_roman_hits >= 2
    has_hi = script_breakdown["devanagari_script"] >= 0.12 or hi_roman_hits >= 2
    has_en = (
        (script_breakdown["latin_script"] >= 0.25 and (en_hits >= 1 or (kn_roman_hits == 0 and hi_roman_hits == 0)))
        or (script_breakdown["latin_script"] >= 0.15 and en_hits >= 2)
    )

    active = [code for code, present in (("kn", has_kn), ("hi", has_hi), ("en", has_en)) if present]
    if not active:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.3, script_breakdown)

    if len(active) == 3:
        code = "kn-hi-en"
        conf = 0.78
    elif active == ["kn", "en"]:
        code = "kn-en"
        conf = 0.82 if kn_chars > 0 else 0.64
    elif active == ["hi", "en"]:
        code = "hi-en"
        conf = 0.82 if hi_chars > 0 else 0.64
    elif active == ["kn", "hi"]:
        code = "kn-hi"
        conf = 0.76
    else:
        code = active[0]
        if code in ("kn", "hi"):
            conf = 0.90 if (kn_chars > 0 or hi_chars > 0) else 0.62
        else:
            conf = 0.86 if en_hits >= 1 else 0.70

    return LanguageResult(
        code=code,
        label=LANGUAGE_LABELS.get(code, "Undetermined"),
        confidence=round(conf, 2),
        script_breakdown=script_breakdown,
    )

