"""Contextual conversation intelligence engine.

Design principles:
- Analyzes conversational context, NOT isolated negative keywords.
- Explicitly distinguishes:
  1. DIRECT_INDICATOR — direct threat, coercion, planning, or distress cues.
  2. REPORTED_SPEECH — speaker quoting/reporting what someone else said.
  3. HYPOTHETICAL — fictional, movie, joking, or negated discussion.
  4. ROUTINE_CONTEXT — ordinary communication.
- Reads versioned detection rules from the database so administrators can
  tune rules without modifying application code.
- Never determines guilt, identity, or criminal intent; outputs are preliminary
  decision-support indicators requiring human officer verification.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.entities import DetectionCategory, DetectionConfigVersion, DetectionRule

# Context markers indicating reported speech (someone reporting a threat)
REPORTED_SPEECH_MARKERS = [
    "he told me", "she told me", "they told me", "he said", "she said", "they said",
    "someone threatened", "heard him say", "heard them say", "lawyer said", "police said",
    "told the officer", "in my statement", "complaint that", "reported that",
    "ಅವರು ಹೇಳಿದರು", "ಅವನು ಹೇಳಿದ", "ಹೇಳಿದ್ದಾನೆ",
    "उसने कहा", "उन्होंने बताया", "किसी ने कहा", "बोल रहा था",
    "avanu helida", "avaru helidru", "usne kaha", "unhone bataya",
]

# Context markers indicating hypothetical, fictional, or negated statements
HYPOTHETICAL_MARKERS = [
    "in the movie", "in that film", "tv serial", "like a joke", "just joking",
    "if someone", "hypothetical", "never would", "would never", "i don't want to hurt",
    "not threatening", "don't hurt", "no violence", "stop fighting", "avoid trouble",
    "ಸಿನಿಮಾದಲ್ಲಿ", "ತಮಾಷೆ", "ಜೋಕ್",
    "फिल्म में", "मज़ाक", "मजाक", "अगर कोई",
    "movie nalli", "joke maadte", "mazak tha", "film mein",
]

# Directness/actionability amplifiers
DIRECT_ACTION_MARKERS = [
    "tonight", "tomorrow", "right now", "when i get out", "when he comes",
    "i will", "we will", "you better", "make sure", "don't tell anyone",
    "keep quiet", "arrange", "deliver", "behind the", "at the gate",
    "ಇಂದು ರಾತ್ರಿ", "ನಾಳೆ", "ನಾನು ಮಾಡುತ್ತೇನೆ", "ಯಾರಿಗೂ ಹೇಳಬೇಡ",
    "आज रात", "कल", "मैं करूँगा", "किसी को मत बताना",
    "naale", "yaarigu helbeda", "aaj raat", "kisi ko mat batana",
]

# Unusual, evasive, or coded speech cues (catches suspicious talk outside fixed rules)
UNUSUAL_TALK_MARKERS = [
    "code word", "coded", "secret message", "secretly", "don't use names",
    "no names", "keep it quiet", "keep quiet", "don't tell anyone", "nobody knows",
    "shift change", "guard is watching", "guards are watching", "after lockdown",
    "pass the package", "drop the package", "hide it", "hidden", "smuggle",
    "contraband", "burn the", "delete the", "signal me", "meet outside",
    "unusual", "suspicious", "strange talk", "whisper",
]

PRIORITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


@dataclass
class ClassificationOutput:
    category_code: str
    category_name: str
    priority: str
    context_classification: str  # DIRECT_INDICATOR | REPORTED_SPEECH | HYPOTHETICAL | ROUTINE_CONTEXT
    confidence: Optional[float]
    explanation: str
    matched_signals: List[str] = field(default_factory=list)
    should_alert: bool = False
    should_create_incident: bool = False
    model_name: str = "contextual-rules-v1"
    config_version: int = 1


class BaseContextualClassifier(ABC):
    """Abstract interface so local transformer/LLM classifiers can plug in cleanly."""

    @abstractmethod
    def classify_segment(
        self,
        text: str,
        language_code: str,
        db: Session,
        neighbor_context: str = "",
    ) -> ClassificationOutput:
        raise NotImplementedError


def _has_marker(haystack: str, markers: List[str]) -> Optional[str]:
    lowered = haystack.lower()
    for m in markers:
        if m.lower() in lowered:
            return m
    return None


def _phrase_matches(text_lower: str, phrase: str) -> bool:
    p = phrase.strip().lower()
    if not p:
        return False
    # For ASCII phrases, prefer word boundary matching where practical
    if p.isascii() and " " not in p and len(p) <= 6:
        return re.search(rf"\b{re.escape(p)}\b", text_lower) is not None
    return p in text_lower


class ContextualRulesClassifier(BaseContextualClassifier):
    """Transparent, versioned contextual classifier combining rules + discourse cues."""

    MODEL_NAME = "contextual-rules-v1"

    def classify_segment(
        self,
        text: str,
        language_code: str,
        db: Session,
        neighbor_context: str = "",
    ) -> ClassificationOutput:
        combined_text = f"{neighbor_context} {text}".strip()
        text_lower = (text or "").lower()
        combined_lower = combined_text.lower()

        latest_ver = (
            db.query(DetectionConfigVersion)
            .order_by(DetectionConfigVersion.version_number.desc())
            .first()
        )
        config_version = latest_ver.version_number if latest_ver else 1

        categories = {
            c.code: c
            for c in db.query(DetectionCategory).filter(DetectionCategory.is_enabled == True).all()  # noqa: E712
        }
        rules = db.query(DetectionRule).filter(DetectionRule.is_enabled == True).all()  # noqa: E712

        reported_marker = _has_marker(combined_text, REPORTED_SPEECH_MARKERS)
        hypothetical_marker = _has_marker(combined_text, HYPOTHETICAL_MARKERS)
        direct_marker = _has_marker(combined_text, DIRECT_ACTION_MARKERS)

        # Score candidate categories from database-configured rules
        # Match current segment first; include neighbor_context only when current segment
        # also contributes a signal or action cue (prevents repeating old alerts on routine lines).
        scores: dict[str, float] = {}
        matched_by_cat: dict[str, List[str]] = {}
        current_has_signal = False

        for rule in rules:
            if rule.category_code not in categories or rule.rule_type == "EXCLUSION":
                continue
            if _phrase_matches(text_lower, rule.phrase):
                current_has_signal = True
                scores[rule.category_code] = scores.get(rule.category_code, 0.0) + float(rule.weight)
                matched_by_cat.setdefault(rule.category_code, []).append(rule.phrase)

        if neighbor_context and (current_has_signal or direct_marker):
            for rule in rules:
                if rule.category_code not in categories or rule.rule_type == "EXCLUSION":
                    continue
                already = matched_by_cat.get(rule.category_code, [])
                if rule.phrase not in already and _phrase_matches(combined_lower, rule.phrase):
                    scores[rule.category_code] = scores.get(rule.category_code, 0.0) + float(rule.weight)
                    matched_by_cat.setdefault(rule.category_code, []).append(rule.phrase)

        # Remove routine if no rule signals matched — check unusual/coded talk & ML baseline
        if not scores:
            unusual_hits = [m for m in UNUSUAL_TALK_MARKERS if m.lower() in combined_lower]
            if not hypothetical_marker and not reported_marker and (
                len(unusual_hits) >= 2 or (len(unusual_hits) == 1 and direct_marker is not None)
            ):
                unusual_marker = unusual_hits[0]
                fallback_code = next(
                    (c for c in ("CODED_COMM", "CONTRABAND", "THREAT", "ABUSE") if c in categories),
                    next((c for c in categories if c != "ROUTINE"), None),
                )
                if fallback_code is not None:
                    cat = categories[fallback_code]
                    return ClassificationOutput(
                        category_code=fallback_code,
                        category_name=cat.name,
                        priority=cat.default_priority,
                        context_classification="DIRECT_INDICATOR",
                        confidence=0.68,
                        explanation=(
                            f"Why flagged: {cat.name} — matched {', '.join(unusual_hits[:3])}. "
                            "Requires human officer verification."
                        ),
                        matched_signals=unusual_hits[:3],
                        should_alert=True,
                        should_create_incident=False,
                        model_name=self.MODEL_NAME,
                        config_version=config_version,
                    )

            if not hypothetical_marker and not reported_marker and "ABUSE" in categories and language_code in ("kn-en", "kn"):
                from app.services.ml_offensive_adapter import get_offensive_ml_classifier

                ml_pred = get_offensive_ml_classifier().predict(text)
                if ml_pred is not None:
                    ml_label, margin = ml_pred
                    if ml_label.startswith("Offensive_") and margin >= 0.35:
                        cat = categories["ABUSE"]
                        return ClassificationOutput(
                            category_code="ABUSE",
                            category_name=cat.name,
                            priority=cat.default_priority,
                            context_classification="DIRECT_INDICATOR",
                            confidence=round(min(0.85, max(0.50, 0.55 + margin * 0.25)), 2),
                            explanation=(
                                f"Preliminary offensive-language flag ({ml_label}, margin {margin}) from trained "
                                "DravidianCodeMix v2 model. Domain note: trained on YouTube comments — human verification required."
                            ),
                            matched_signals=[ml_label],
                            should_alert=True,
                            should_create_incident=False,
                            model_name="dcm-kn-en-charword-v2+rules",
                            config_version=config_version,
                        )

            return ClassificationOutput(
                category_code="ROUTINE",
                category_name=categories["ROUTINE"].name if "ROUTINE" in categories else "Routine Communication",
                priority="INFO",
                context_classification="ROUTINE_CONTEXT",
                confidence=0.88,
                explanation="No configured threat, abuse, distress, or prohibited-activity indicators detected in segment.",
                matched_signals=[],
                should_alert=False,
                should_create_incident=False,
                model_name=self.MODEL_NAME,
                config_version=config_version,
            )

        # Pick strongest category
        best_code = max(scores.keys(), key=lambda c: (scores[c], PRIORITY_RANK.get(categories[c].default_priority, 0)))
        cat = categories[best_code]
        raw_score = scores[best_code]
        matched = matched_by_cat.get(best_code, [])

        # Apply contextual adjustment — crucial requirement from PS-7
        if hypothetical_marker:
            context_cls = "HYPOTHETICAL"
            adjusted_score = min(0.32, raw_score * 0.42)
            priority = "LOW"
            should_alert = False
            should_incident = False
            explanation = (
                f"Candidate indicator(s) for '{cat.name}' detected ({', '.join(matched[:3])}), "
                f"but contextual cue '{hypothetical_marker}' suggests hypothetical, negated, or fictional speech. "
                "Suppressed from automatic alert escalation; retained for officer audit."
            )
        elif reported_marker:
            context_cls = "REPORTED_SPEECH"
            adjusted_score = min(0.58, raw_score * 0.68)
            priority = "LOW" if cat.default_priority in ("LOW", "MEDIUM") else "MEDIUM"
            should_alert = best_code == "EMERGENCY_DISTRESS"
            should_incident = False
            explanation = (
                f"Phrase(s) associated with '{cat.name}' ({', '.join(matched[:3])}) appear in reported speech "
                f"(context cue: '{reported_marker}'). Lowered priority — verify whether the speaker is reporting "
                "a third-party threat rather than issuing one."
            )
        else:
            context_cls = "DIRECT_INDICATOR"
            bonus = 0.14 if direct_marker else 0.0
            adjusted_score = min(0.95, 0.42 + (raw_score * 0.38) + bonus)
            priority = cat.default_priority
            # A single-word keyword alone must NOT raise an alert (highlight only);
            # require 2+ matched signals, or a multi-word high-severity phrase (>=0.78),
            # or a strong signal (>=0.55) paired with an actionability/plan cue.
            is_multiword_severe = len(matched) == 1 and " " in matched[0] and raw_score >= 0.78
            has_sufficient_evidence = (
                len(matched) >= 2
                or is_multiword_severe
                or (direct_marker is not None and raw_score >= 0.55)
            )
            should_alert = adjusted_score >= 0.54 and best_code != "ROUTINE" and has_sufficient_evidence
            should_incident = (
                should_alert
                and cat.auto_incident_enabled
                and PRIORITY_RANK.get(priority, 0) >= PRIORITY_RANK["MEDIUM"]
            )
            action_note = f" + cue '{direct_marker}'" if direct_marker else ""
            if should_alert:
                explanation = (
                    f"Why flagged: {cat.name} — matched {', '.join(matched[:4])}{action_note}. "
                    "Requires human verification."
                )
            else:
                explanation = (
                    f"Keyword highlight only ({', '.join(matched[:3])}); "
                    "no threat or plan context — no alert raised."
                )

        return ClassificationOutput(
            category_code=best_code,
            category_name=cat.name,
            priority=priority,
            context_classification=context_cls,
            confidence=round(adjusted_score, 2),
            explanation=explanation,
            matched_signals=matched,
            should_alert=should_alert,
            should_create_incident=should_incident,
            model_name=self.MODEL_NAME,
            config_version=config_version,
        )


def get_contextual_classifier() -> BaseContextualClassifier:
    return ContextualRulesClassifier()

