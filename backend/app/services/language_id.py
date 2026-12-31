"""Segment-level multilingual language identification.

Supports Kannada (kn), Hindi (hi), English (en), and mixed-language segments
(kn-en, hi-en, kn-hi-en) via Unicode script distribution and romanised lexical
cues. Returns 'und' (Undetermined) when there is insufficient signal rather
than fabricating a language classification.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

LANGUAGE_LABELS: Dict[str, str] = {
    "en": "English",
    "kn": "Kannada (ಕನ್ನಡ)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "te": "Telugu (తెలుగు)",
    "ml": "Malayalam (മലയാളം)",
    "kn-en": "Mixed Kannada–English",
    "hi-en": "Mixed Hindi–English",
    "ta-en": "Mixed Tamil–English",
    "te-en": "Mixed Telugu–English",
    "ml-en": "Mixed Malayalam–English",
    "kn-hi": "Mixed Kannada–Hindi",
    "kn-hi-en": "Mixed Kannada–Hindi–English",
    "und": "Undetermined",
}

# Common borrowed English technical/facility loanwords that alone should not trigger a language switch
ENGLISH_TECHNICAL_LOANWORDS = {
    "phone", "mobile", "sim", "charger", "gate", "block", "cell", "jail", "court",
    "police", "doctor", "hospital", "number", "time", "ok", "okay", "sir", "madam",
    "auto", "bus", "video", "call", "visit", "pass", "id", "card", "bag",
}

LID_METHOD = "unicode-script+lexical-lid"
LID_MODEL_VERSION = "lid-codemix-v2"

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
    is_code_mixed: bool = False
    method: str = LID_METHOD
    model_version: str = LID_MODEL_VERSION


def identify_segment_language(text: str, min_confidence: Optional[float] = None) -> LanguageResult:
    """Identify language(s) present in a single transcript segment without forcing ambiguous single words."""
    cleaned = (text or "").strip()
    if len(cleaned) < 2:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.0, {})

    kn_chars = 0
    hi_chars = 0
    ta_chars = 0
    te_chars = 0
    ml_chars = 0
    latin_chars = 0

    for ch in cleaned:
        cp = ord(ch)
        if 0x0C80 <= cp <= 0x0CFF:
            kn_chars += 1
        elif 0x0900 <= cp <= 0x097F:
            hi_chars += 1
        elif 0x0B80 <= cp <= 0x0BFF:
            ta_chars += 1
        elif 0x0C00 <= cp <= 0x0C7F:
            te_chars += 1
        elif 0x0D00 <= cp <= 0x0D7F:
            ml_chars += 1
        elif ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
            latin_chars += 1

    total_alpha = kn_chars + hi_chars + ta_chars + te_chars + ml_chars + latin_chars
    if total_alpha == 0:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.0, {})

    script_breakdown = {
        "kannada_script": round(kn_chars / total_alpha, 3),
        "devanagari_script": round(hi_chars / total_alpha, 3),
        "tamil_script": round(ta_chars / total_alpha, 3),
        "telugu_script": round(te_chars / total_alpha, 3),
        "malayalam_script": round(ml_chars / total_alpha, 3),
        "latin_script": round(latin_chars / total_alpha, 3),
    }

    tokens = re.findall(r"[a-zA-Z]+", cleaned.lower())
    non_loan_latin_tokens = [t for t in tokens if t not in ENGLISH_TECHNICAL_LOANWORDS]
    kn_roman_hits = sum(1 for t in tokens if t in ROMANISED_KANNADA_CUES)
    hi_roman_hits = sum(1 for t in tokens if t in ROMANISED_HINDI_CUES)
    en_hits = sum(1 for t in non_loan_latin_tokens if t in COMMON_ENGLISH_CUES)

    has_kn = script_breakdown["kannada_script"] >= 0.12 or kn_roman_hits >= 2
    has_hi = script_breakdown["devanagari_script"] >= 0.12 or hi_roman_hits >= 2
    has_ta = script_breakdown["tamil_script"] >= 0.12
    has_te = script_breakdown["telugu_script"] >= 0.12
    has_ml = script_breakdown["malayalam_script"] >= 0.12

    any_indic = has_kn or has_hi or has_ta or has_te or has_ml
    if any_indic:
        # Avoid treating a single isolated English technical/loanword as a language switch,
        # while still detecting multi-word English code-mixing (e.g. "कल visit के time आना है").
        all_en_hits = sum(1 for t in tokens if t in COMMON_ENGLISH_CUES)
        has_en = (
            len(non_loan_latin_tokens) >= 2 and script_breakdown["latin_script"] >= 0.22
        ) or (en_hits >= 2 and script_breakdown["latin_script"] >= 0.18) or (
            len(tokens) >= 2 and all_en_hits >= 2 and script_breakdown["latin_script"] >= 0.35
        )
    else:
        # Single ambiguous Latin token -> Undetermined
        if len(tokens) <= 1 and len(cleaned) < 12:
            return LanguageResult("und", LANGUAGE_LABELS["und"], 0.25, script_breakdown)
        has_en = (
            (script_breakdown["latin_script"] >= 0.25 and (en_hits >= 1 or (kn_roman_hits == 0 and hi_roman_hits == 0)))
            or (script_breakdown["latin_script"] >= 0.15 and en_hits >= 2)
        )

    active = [
        code
        for code, present in (("kn", has_kn), ("hi", has_hi), ("ta", has_ta), ("te", has_te), ("ml", has_ml), ("en", has_en))
        if present
    ]
    if not active:
        return LanguageResult("und", LANGUAGE_LABELS["und"], 0.3, script_breakdown)

    is_mixed = len(active) >= 2
    if active == ["kn", "hi", "en"]:
        code, conf = "kn-hi-en", 0.78
    elif active == ["kn", "en"]:
        code, conf = "kn-en", (0.82 if kn_chars > 0 else 0.64)
    elif active == ["hi", "en"]:
        code, conf = "hi-en", (0.82 if hi_chars > 0 else 0.64)
    elif active == ["ta", "en"]:
        code, conf = "ta-en", 0.82
    elif active == ["te", "en"]:
        code, conf = "te-en", 0.82
    elif active == ["ml", "en"]:
        code, conf = "ml-en", 0.82
    elif active == ["kn", "hi"]:
        code, conf = "kn-hi", 0.76
    elif len(active) > 1:
        code, conf = f"{active[0]}-en" if "en" in active else f"{active[0]}-{active[1]}", 0.75
    else:
        code = active[0]
        if code in ("kn", "hi", "ta", "te", "ml"):
            conf = 0.90 if (kn_chars + hi_chars + ta_chars + te_chars + ml_chars) > 0 else 0.62
        else:
            conf = 0.86 if en_hits >= 1 else 0.70

    if min_confidence is not None and conf < float(min_confidence):
        return LanguageResult("und", LANGUAGE_LABELS["und"], round(conf, 2), script_breakdown, is_code_mixed=False)

    return LanguageResult(
        code=code,
        label=LANGUAGE_LABELS.get(code, code),
        confidence=round(conf, 2),
        script_breakdown=script_breakdown,
        is_code_mixed=is_mixed,
    )


def analyze_language_transitions(segments: Sequence[Any]) -> Dict[str, Any]:
    """Analyze language distribution, code-mixed counts, and transition points across ordered segments."""
    if not segments:
        return {
            "primary_language": "und",
            "secondary_languages": [],
            "transition_points": [],
            "mixed_segment_count": 0,
            "unknown_segment_count": 0,
            "language_distribution": {},
            "total_segments": 0,
        }

    counts: Dict[str, int] = {}
    mixed_count = 0
    unknown_count = 0
    transitions: List[Dict[str, Any]] = []
    prev_lang: Optional[str] = None

    for seg in segments:
        code = getattr(seg, "language_code", None) or "und"
        counts[code] = counts.get(code, 0) + 1
        if code == "und":
            unknown_count += 1
        if getattr(seg, "is_code_mixed", False) or ("-" in code):
            mixed_count += 1
        if prev_lang is not None and code != prev_lang and code != "und" and prev_lang != "und":
            transitions.append({
                "segment_id": getattr(seg, "id", None),
                "segment_index": getattr(seg, "segment_index", 0),
                "timestamp_sec": getattr(seg, "start_time_sec", 0.0),
                "from_language": prev_lang,
                "to_language": code,
            })
        if code != "und":
            prev_lang = code

    total = len(segments)
    ranked = sorted(
        [(k, v) for k, v in counts.items() if k != "und"],
        key=lambda kv: kv[1],
        reverse=True,
    )
    primary = ranked[0][0] if ranked else "und"
    secondary = [k for k, _ in ranked[1:]]
    distribution = {k: round((v / total) * 100.0, 1) for k, v in counts.items()}

    return {
        "primary_language": primary,
        "secondary_languages": secondary,
        "transition_points": transitions,
        "mixed_segment_count": mixed_count,
        "unknown_segment_count": unknown_count,
        "language_distribution": distribution,
        "total_segments": total,
    }


def _levenshtein(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    n, m = len(seq_a), len(seq_b)
    dp = list(range(m + 1))
    for i in range(1, n + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, m + 1):
            cur = dp[j]
            cost = 0 if seq_a[i - 1] == seq_b[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    return dp[m]


def evaluate_language_quality(samples: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Reproducible evaluation of WER, CER, LID accuracy, and code-mixed precision/recall."""
    if not samples:
        return {"sample_count": 0, "by_language": {}, "lid_accuracy": 0.0, "codemix_precision": 0.0, "codemix_recall": 0.0}

    lid_correct = 0
    tp = fp = fn = 0
    by_lang: Dict[str, Dict[str, Any]] = {}

    for item in samples:
        ref = (item.get("reference_text") or "").strip()
        hyp = (item.get("hypothesis_text") or "").strip()
        exp_lang = item.get("expected_language", "und")
        pred = identify_segment_language(hyp or ref)
        if pred.code == exp_lang:
            lid_correct += 1

        exp_mixed = bool(item.get("expected_code_mixed", "-" in exp_lang))
        if pred.is_code_mixed and exp_mixed:
            tp += 1
        elif pred.is_code_mixed and not exp_mixed:
            fp += 1
        elif not pred.is_code_mixed and exp_mixed:
            fn += 1

        ref_words = ref.split()
        hyp_words = hyp.split()
        wer = (_levenshtein(ref_words, hyp_words) / len(ref_words)) if ref_words else 0.0
        cer = (_levenshtein(list(ref), list(hyp)) / len(ref)) if ref else 0.0

        bucket = by_lang.setdefault(exp_lang, {"count": 0, "wer_sum": 0.0, "cer_sum": 0.0, "lid_hits": 0})
        bucket["count"] += 1
        bucket["wer_sum"] += wer
        bucket["cer_sum"] += cer
        if pred.code == exp_lang:
            bucket["lid_hits"] += 1

    n = len(samples)
    summary_by_lang = {
        k: {
            "count": v["count"],
            "avg_wer": round(v["wer_sum"] / v["count"], 4),
            "avg_cer": round(v["cer_sum"] / v["count"], 4),
            "lid_accuracy": round(v["lid_hits"] / v["count"], 4),
        }
        for k, v in by_lang.items()
    }
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    return {
        "sample_count": n,
        "lid_accuracy": round(lid_correct / n, 4),
        "codemix_precision": precision,
        "codemix_recall": recall,
        "by_language": summary_by_lang,
    }

