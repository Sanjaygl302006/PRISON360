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
    "news report", "in the news", "newspaper", "article said", "on tv", "headline",
    "according to police", "court hearing", "read in the paper",
    "ಅವರು ಹೇಳಿದರು", "ಅವನು ಹೇಳಿದ", "ಅವಳು ಹೇಳಿದಳು", "ಹೇಳಿದ್ದಾನೆ", "ಸುದ್ದಿಯಲ್ಲಿ", "ಪೇಪರ್‌ನಲ್ಲಿ", "ಟಿವಿಯಲ್ಲಿ",
    "उसने कहा", "उन्होंने बताया", "किसी ने कहा", "बोल रहा था", "समाचार में", "खबर में", "अखबार में",
    "avanu helida", "avaru helidru", "usne kaha", "unhone bataya",
]

# Context markers indicating hypothetical, fictional, or negated statements
HYPOTHETICAL_MARKERS = [
    "in the movie", "in that film", "tv serial", "like a joke", "just joking",
    "if someone", "hypothetical", "never would", "would never", "i don't want to hurt",
    "not threatening", "don't hurt", "no violence", "stop fighting", "avoid trouble",
    "ಸಿನಿಮಾದಲ್ಲಿ", "ಚಿತ್ರದಲ್ಲಿ", "ತಮಾಷೆ", "ಜೋಕ್", "ಸುಮ್ಮನೆ ಹೇಳಿದೆ",
    "फिल्म में", "मज़ाक", "मजाक", "अगर कोई", "कहानी में",
    "movie nalli", "joke maadte", "mazak tha", "film mein",
]

# Directness/actionability amplifiers
DIRECT_ACTION_MARKERS = [
    "tonight", "tomorrow", "right now", "when i get out", "when he comes",
    "i will", "we will", "you better", "make sure", "don't tell anyone",
    "keep quiet", "arrange", "deliver", "behind the", "at the gate",
    "ಇಂದು ರಾತ್ರಿ", "ನಾಳೆ", "ನಾನು ಮಾಡುತ್ತೇನೆ", "ಯಾರಿಗೂ ಹೇಳಬೇಡ", "ಈಗಲೇ", "ರೆಡಿ ಇರು", "ಸಿದ್ಧ ಇರು",
    "आज रात", "कल", "मैं करूँगा", "किसी को मत बताना", "अभी", "तैयार रहो",
    "naale", "yaarigu helbeda", "aaj raat", "kisi ko mat batana",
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
    evidence_strength: str = "RULE_BASED_SCORE"  # RULE_BASED_SCORE | AUXILIARY_ML_SCORE | SUPPRESSED_BY_CONTEXT | NO_INDICATOR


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
        direct_marker = _has_marker(text, DIRECT_ACTION_MARKERS)

        # Score candidate categories from database-configured rules
        scores: dict[str, float] = {}
        matched_by_cat: dict[str, List[str]] = {}

        for rule in rules:
            if rule.category_code not in categories:
                continue
            if rule.rule_type == "EXCLUSION":
                continue
            if _phrase_matches(text_lower, rule.phrase):
                scores[rule.category_code] = scores.get(rule.category_code, 0.0) + float(rule.weight)
                matched_by_cat.setdefault(rule.category_code, []).append(rule.phrase)

        # Remove routine if no rule signals matched — check approved ML offensive baseline on Kannada/code-mixed text only
        if not scores:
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
                            evidence_strength="AUXILIARY_ML_SCORE",
                        )

            return ClassificationOutput(
                category_code="ROUTINE",
                category_name=categories["ROUTINE"].name if "ROUTINE" in categories else "Routine Communication",
                priority="INFO",
                context_classification="ROUTINE_CONTEXT",
                confidence=None,
                explanation="No configured threat, abuse, distress, or prohibited-activity indicators detected in segment.",
                matched_signals=[],
                should_alert=False,
                should_create_incident=False,
                model_name=self.MODEL_NAME,
                config_version=config_version,
                evidence_strength="NO_INDICATOR",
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
            ev_strength = "SUPPRESSED_BY_CONTEXT"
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
            ev_strength = "SUPPRESSED_BY_CONTEXT"
            explanation = (
                f"Phrase(s) associated with '{cat.name}' ({', '.join(matched[:3])}) appear in reported speech or news context "
                f"(context cue: '{reported_marker}'). Lowered priority — verify whether the speaker is quoting/reporting "
                "rather than issuing a direct statement."
            )
        else:
            context_cls = "DIRECT_INDICATOR"
            bonus = 0.14 if direct_marker else 0.0
            adjusted_score = min(0.95, 0.42 + (raw_score * 0.38) + bonus)
            priority = cat.default_priority
            should_alert = adjusted_score >= 0.54 and best_code != "ROUTINE"
            should_incident = (
                should_alert
                and cat.auto_incident_enabled
                and PRIORITY_RANK.get(priority, 0) >= PRIORITY_RANK["MEDIUM"]
            )
            ev_strength = "RULE_BASED_SCORE"
            action_note = f" Actionability cue detected ('{direct_marker}')." if direct_marker else ""
            explanation = (
                f"Preliminary rule-based indicator for '{cat.name}' based on signal(s): {', '.join(matched[:4])}."
                f"{action_note} Score is a rule-based indicator strength (not a calibrated probability). "
                "No mitigating hypothetical or reported-speech markers found in surrounding context. "
                "Requires human officer verification."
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
            evidence_strength=ev_strength,
        )


def get_contextual_classifier() -> BaseContextualClassifier:
    return ContextualRulesClassifier()

