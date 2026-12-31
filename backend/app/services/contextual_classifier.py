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
    "அவன் சொன்னான்", "அவர்கள் சொன்னார்கள்", "செய்தியில்",
    "उसने कहा", "उन्होंने बताया", "किसी ने कहा", "बोल रहा था", "समाचार में", "खबर में", "अखबार में",
    "avanu helida", "avaru helidru", "usne kaha", "unhone bataya",
]

# Context markers indicating hypothetical, fictional, or negated statements
HYPOTHETICAL_MARKERS = [
    "in the movie", "in that film", "tv serial", "like a joke", "just joking",
    "if someone", "hypothetical", "never would", "would never", "i don't want to hurt",
    "not threatening", "don't hurt", "no violence", "stop fighting", "avoid trouble",
    "ಸಿನಿಮಾದಲ್ಲಿ", "ಚಿತ್ರದಲ್ಲಿ", "ತಮಾಷೆ", "ಜೋಕ್", "ಸುಮ್ಮನೆ ಹೇಳಿದೆ",
    "படத்தில்", "சினிமாவில்", "தமாஷ்", "ஜோக்",
    "फिल्म में", "मज़ाक", "मजाक", "अगर कोई", "कहानी में",
    "movie nalli", "joke maadte", "mazak tha", "film mein",
]

# Directness/actionability amplifiers
DIRECT_ACTION_MARKERS = [
    "tonight", "tomorrow", "right now", "when i get out", "when he comes",
    "i will", "we will", "you better", "make sure", "don't tell anyone",
    "keep quiet", "arrange", "deliver", "behind the", "at the gate",
    "ಇಂದು ರಾತ್ರಿ", "ನಾಳೆ", "ನಾನು ಮಾಡುತ್ತೇನೆ", "ಯಾರಿಗೂ ಹೇಳಬೇಡ", "ಈಗಲೇ", "ರೆಡಿ ಇರು", "ಸಿದ್ಧ ಇರು",
    "நாளைக்கு", "நாளை", "இப்பவே", "ரெடியா இரு", "ready-ஆ",
    "आज रात", "कल", "मैं करूँगा", "किसी को मत बताना", "अभी", "तैयार रहो",
    "ఈ రోజు రాత్రి", "రేపు", "నేను చేస్తాను", "ఎవరికీ చెప్పకు", "ఇప్పుడే", "సిద్ధంగా ఉండు",
    "आज रात्री", "उद्या", "मी करीन", "कोणालाही सांगू नकोस", "आत्ताच", "तयार राहा",
    "ഇന്ന് രാത്രി", "നാളെ", "ഞാൻ ചെയ്യാം", "ആരോടും പറയരുത്", "ഇപ്പോൾ തന്നെ",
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
    # Kannada / Tamil / Hindi / Telugu / Marathi / Malayalam suspicious & coded talk cues
    "ರಹಸ್ಯ", "ಕೋಡ್ ವರ್ಡ್", "ಯಾರಿಗೂ ಹೇಳಬೇಡ", "ಗಾರ್ಡ್ ನೋಡ್ತಿದ್ದಾರೆ", "ಶಿಫ್ಟ್ ಚೇಂಜ್", "ಪ್ಯಾಕೆಟ್",
    "ரகசியம்", "யாருக்கும் சொல்லாதே", "காவலர் பார்க்கிறார்", "கோடு வேர்ட்", "பாக்கெட்",
    "कोड वर्ड", "गुप्त संदेश", "किसी को मत बताना", "गार्ड देख रहा है", "शिफ्ट चेंज",
    "రహస్యం", "కోడ్ వర్డ్", "ఎవరికీ చెప్పకు", "గార్డు చూస్తున్నాడు", "ప్యాకెట్",
    "गुप्त संदेश", "कोड वर्ड", "कोणालाही सांगू नकोस", "गार्ड बघतोय", "पॅकेट",
    "രഹസ്യം", "കോഡ് വേർഡ്", "ആരോടും പറയരുത്", "ഗാർഡ് നോക്കുന്നുണ്ട്",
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
    model_version: str = "1.0.0"
    language_id_version: str = "lid-script-v1"
    config_version: int = 1
    rule_match_strength: Optional[float] = None
    matched_rules: List[dict] = field(default_factory=list)
    explanation_details: dict = field(default_factory=dict)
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


# Word-order-independent multilingual concept pairs for code-mixed speech
# (e.g., "jail-ಇಂದ jump", "car-ಇಂದ horn", "நான் horn அடிச்சிட்ட அப்புறமா நீ jump அடி").
# Each tuple: (category_code, weight, group_a_terms, group_b_terms)
# Both a term from group_a AND a term from group_b must match (order-independent).
# Still gated by HYPOTHETICAL / REPORTED_SPEECH suppression!
CODE_MIX_COOCCURRENCE_RULES: List[tuple[str, float, List[str], List[str]]] = [
    (
        "ESCAPE",
        0.84,
        [
            "jail", "prison", "wall", "fence", "lock", "bar", "bars", "cell", "another state", "other state",
            "ಜೈಲ್", "ಜೈಲು", "ಗೋಡೆ", "ಬೀಗ", "ಸರಳು", "ಹೊರಗಡೆ",
            "ஜெயில்", "சிறை", "சுவர்", "பூட்டு", "வெளியே",
            "जेल", "दीवार", "ताला", "बाहर",
            "జైలు", "జైల్", "గోడ", "తాళం", "బయటకు",
            "तुरुंग", "जेल", "भिंत", "कुलूप", "बाहेर",
            "ജയിൽ", "മതിൽ", "പൂട്ട്", "പുറത്ത്",
        ],
        [
            "jump", "jumping", "jumped", "climb", "climbing", "escape", "escaping", "escaped", "escape plan",
            "break", "breaking", "slip", "sneak", "sneaking", "cut", "flee", "fleeing", "fled", "run away",
            "ಜಂಪ್", "ಹಾರ", "ಹಾರಿ", "ತಪ್ಪಿಸ", "ಪಾರಾಗ", "ಓಡಿ", "ಮುರಿ",
            "குதி", "தப்பி", "தப்பிக்க", "பாய்", "உடை", "ஓடி",
            "जंप", "फांद", "भाग", "फरार", "एस्केप", "तोड़",
            "దూక", "తప్పించు", "పారిపో", "పగలగొట్టు",
            "उडी", "पळून", "सुटका", "तोड", "फरार",
            "ചാട", "രക്ഷപ്പെട", "ഓടിപ്പോ", "പൊട്ടിക്ക",
        ],
    ),
    (
        "COORDINATED_ACTIVITY",
        0.74,
        [
            "horn", "signal", "flash", "whistle",
            "ಹಾರ್ನ್", "ಸಿಗ್ನಲ್", "ಸನ್ನೆ",
            "ஹார்ன்", "சிக்னல்",
            "हॉर्न", "इशारा", "सिग्नल",
            "హార్న్", "సిగ్నల్", "సైగ",
            "हॉर्न", "सिग्नल", "इशारा",
            "ഹോൺ", "സിഗ്നൽ",
        ],
        [
            "car", "bike", "van", "gate", "jump", "jumping", "wall", "jail", "outside", "ready", "escape", "escaping", "leave", "run",
            "ಕಾರು", "ಬೈಕ್", "ಗೇಟ್", "ಜಂಪ್", "ಜೈಲ್", "ಹೊರಗೆ", "ಹೊರಗಡೆ", "ರೆಡಿ", "ಹೋಗ್ಬಿಡೋಣ", "ಬಂದುಬಿಡು",
            "கார்", "பைக்", "கேட்", "வெளியே", "போயிடலாம்",
            "गाड़ी", "गेट", "बाहर", "तैयार", "भाग",
            "కారు", "బైక్", "గేటు", "బయట", "సిద్ధం", "పారిపో",
            "गाडी", "बाइक", "गेट", "बाहेर", "तयार", "पळून",
            "കാർ", "ബൈക്ക്", "ഗേറ്റ്", "പുറത്ത്", "തയ്യാർ",
        ],
    ),
    (
        "COORDINATED_ACTIVITY",
        0.72,
        [
            "car", "bike", "van", "vehicle",
            "ಕಾರು", "ಬೈಕ್", "ವಾಹನ",
            "கார்", "பைக்",
            "गाड़ी", "बाइक",
            "కారు", "బైక్", "వాహనం",
            "गाडी", "बाइक", "वाहन",
            "കാർ", "ബൈക്ക്", "വാഹനം",
        ],
        [
            "gate", "outside", "wait", "ready", "horn", "tools", "shift", "pick up", "escape", "escaping", "jail",
            "ಗೇಟ್", "ಹೊರಗೆ", "ಹೊರಗಡೆ", "ಕಾಯ", "ರೆಡಿ", "ಶಿಫ್ಟ್", "ಜೈಲ್", "ಬಂದುಬಿಡು",
            "கேட்", "வெளியே", "ரெடி", "காத்திரு",
            "गेट", "बाहर", "इंतजार", "शिफ्ट", "जेल",
            "గేటు", "బయట", "సిద్ధం", "ఎదురుచూడు", "జైలు",
            "गेट", "बाहेर", "तयार", "वाट", "तुरुंग",
            "ഗേറ്റ്", "പുറത്ത്", "തയ്യാർ", "ജയിൽ",
        ],
    ),
    (
        "PROHIBITED_ACTIVITY",
        0.76,
        [
            "phone", "mobile", "sim", "charger", "packet", "drugs", "ganja", "weed", "contraband", "blade", "tools",
            "ಫೋನ್", "ಮೊಬೈಲ್", "ಸಿಮ್", "ಪ್ಯಾಕೆಟ್", "ಗಾಂಜಾ", "ಡ್ರಗ್ಸ್", "ಸಾಮಾನು",
            "போன்", "மொபைல்", "சிம்", "கஞ்சா", "டூல்ஸ்",
            "फोन", "मोबाइल", "सिम", "पैकेट", "गांजा", "ड्रग्स",
            "ఫోన్", "మొబైల్", "సిమ్", "ప్యాకెట్", "గంజాయి", "డ్రగ్స్",
            "फोन", "मोबाईल", "सिम", "पॅकेट", "गांजा", "ड्रग्ज",
            "ഫോൺ", "മൊബൈൽ", "സിം", "പാക്കറ്റ്", "കഞ്ചാവ്",
        ],
        [
            "hide", "smuggle", "inside", "sneak", "pass", "throw", "keep hidden", "secretly", "conceal",
            "ಒಳಗೆ", "ಬಚ್ಚಿ", "ಕಳ್ಳಸಾಗಣೆ", "ಹೈಡ್", "ತಗೊಂಡು ಬಂದು",
            "உள்ளே", "ஒளி", "மறைத்து", "கொண்டு வா",
            "अंदर", "छुपा", "तस्करी", "पहुंचा",
            "లోపల", "దాచు", "అక్రమ రవాణా", "తీసుకురా",
            "आत", "लपव", "तस्करी", "घेऊन ये",
            "ഉള്ളിൽ", "ഒളിപ്പിക്ക", "കടത്തുക",
        ],
    ),
    (
        "VIOLENCE",
        0.82,
        [
            "knife", "blade", "weapon", "weapons", "gun", "pistol", "bomb", "rod", "machete",
            "ಚಾಕು", "ಕತ್ತಿ", "ಆಯುಧ", "ಬಂದೂಕು", "ಬಾಂಬ್", "ರಾಡ್", "ನೈಫ್", "ವೆಪನ್",
            "கத்தி", "துப்பாக்கி", "ஆயுதம்", "வெடிகுண்டு",
            "चाकू", "हथियार", "बंदूक", "पिस्तौल", "बम",
            "కత్తి", "తుపాకీ", "ఆయుధం", "బాంబు",
            "चाकू", "शस्त्र", "बंदूक", "बॉम्ब",
            "കത്തി", "തോക്ക്", "ആയുധം", "ബോംബ്",
        ],
        [
            "bring", "ready", "hide", "inside", "attack", "stab", "hit", "kill", "shoot", "fight",
            "ತಗೊಂಡು", "ತಾ", "ರೆಡಿ", "ಒಳಗೆ", "ಹೊಡೆ", "ದಾಳಿ", "ಹಲ್ಲೆ", "ಕೊಲ್ಲು",
            "கொண்டு", "ரெடி", "உள்ளே", "அடி", "வெட்டு", "தாக்கு",
            "लाओ", "तैयार", "अंदर", "मार", "हमला",
            "తీసుకురా", "సిద్ధం", "లోపల", "దాడి", "కొట్టు", "చంపు",
            "आण", "तयार", "आत", "हल्ला", "मार",
            "കൊണ്ടുവാ", "തയ്യാർ", "ഉള്ളിൽ", "ആക്രമിക്ക",
        ],
    ),
    (
        "BRIBERY",
        0.78,
        [
            "guard", "officer", "warden", "constable", "police", "staff",
            "ಗಾರ್ಡ್", "ಅಧಿಕಾರಿ", "ಕಾವಲುಗಾರ", "ಪೊಲೀಸ್",
            "கார்டு", "ஆபீசர்", "காவலர்", "போலீஸ்",
            "गार्ड", "अधिकारी", "अफसर", "पुलिस",
            "గార్డు", "అధికారి", "పోలీస్",
            "गार्ड", "अधिकारी", "पोलीस",
            "ഗാർഡ്", "ഉദ്യോഗസ്ഥൻ", "പോലീസ്",
        ],
        [
            "bribe", "pay", "cash", "money", "settle", "under table", "manage",
            "ಲಂಚ", "ಹಣ", "ದುಡ್ಡು", "ಸೆಟ್ಟಿಂಗ್", "ಕೊಟ್ಟು",
            "லஞ்சம்", "பணம்", "கொடுத்து",
            "रिश्वत", "घूस", "पैसा", "पैसे", "सेटिंग",
            "లంచం", "డబ్బు", "ఇచ్చి", "సెట్టింగ్",
            "लाच", "पैसे", "देऊन", "सेटिंग",
            "കൈക്കൂലി", "പണം", "കൊടുത്ത്",
        ],
    ),
]


def _term_matches(text_lower: str, term: str) -> bool:
    t = term.strip().lower()
    if not t:
        return False
    if t.isascii() and " " not in t:
        # Word boundary prevents matching inside unrelated words while matching hyphenated code-mix like "jail-ಇಂದ"
        return re.search(rf"\b{re.escape(t)}\b", text_lower) is not None
    return t in text_lower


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
        matched_rules_by_cat: dict[str, List[dict]] = {}
        current_has_signal = False

        for rule in rules:
            if rule.category_code not in categories or rule.rule_type == "EXCLUSION":
                continue
            if _phrase_matches(text_lower, rule.phrase):
                current_has_signal = True
                scores[rule.category_code] = scores.get(rule.category_code, 0.0) + float(rule.weight)
                matched_by_cat.setdefault(rule.category_code, []).append(rule.phrase)
                matched_rules_by_cat.setdefault(rule.category_code, []).append({
                    "rule_id": rule.id,
                    "phrase": rule.phrase,
                    "category_code": rule.category_code,
                    "rule_type": rule.rule_type,
                    "weight": float(rule.weight),
                    "language_code": rule.language_code,
                    "version": rule.version,
                    "source": "db_rule",
                })

        if neighbor_context and (current_has_signal or direct_marker):
            for rule in rules:
                if rule.category_code not in categories or rule.rule_type == "EXCLUSION":
                    continue
                already = matched_by_cat.get(rule.category_code, [])
                if rule.phrase not in already and _phrase_matches(combined_lower, rule.phrase):
                    scores[rule.category_code] = scores.get(rule.category_code, 0.0) + float(rule.weight)
                    matched_by_cat.setdefault(rule.category_code, []).append(rule.phrase)
                    matched_rules_by_cat.setdefault(rule.category_code, []).append({
                        "rule_id": rule.id,
                        "phrase": rule.phrase,
                        "category_code": rule.category_code,
                        "rule_type": rule.rule_type,
                        "weight": float(rule.weight),
                        "language_code": rule.language_code,
                        "version": rule.version,
                        "source": "neighbor_db_rule",
                    })

        # Evaluate order-independent multilingual co-occurrence rules (code-mixed & multi-script)
        for cat_code, weight, group_a, group_b in CODE_MIX_COOCCURRENCE_RULES:
            if cat_code not in categories:
                continue
            hit_a = next((t for t in group_a if _term_matches(text_lower, t)), None)
            hit_b = next((t for t in group_b if _term_matches(text_lower, t)), None)
            if not (hit_a and hit_b) and neighbor_context:
                hit_a = hit_a or next((t for t in group_a if _term_matches(combined_lower, t)), None)
                hit_b = hit_b or next((t for t in group_b if _term_matches(combined_lower, t)), None)
            if hit_a and hit_b:
                pair_label = f"{hit_a} + {hit_b}"
                already = matched_by_cat.get(cat_code, [])
                if pair_label not in already:
                    current_has_signal = True
                    scores[cat_code] = scores.get(cat_code, 0.0) + float(weight)
                    matched_by_cat.setdefault(cat_code, []).append(hit_a)
                    matched_by_cat[cat_code].append(hit_b)
                    matched_rules_by_cat.setdefault(cat_code, []).append({
                        "rule_id": f"codemix-{cat_code.lower()}",
                        "phrase": pair_label,
                        "category_code": cat_code,
                        "rule_type": "CODE_MIX_COOCCURRENCE",
                        "weight": float(weight),
                        "language_code": language_code,
                        "version": config_version,
                        "source": "code_mix_cooccurrence",
                    })

        # Evaluate configurable YAML custom keywords (validated & versioned)
        from app.services.custom_keywords import match_custom_keywords

        for hit in match_custom_keywords(text):
            target_cat = hit["category_code"]
            if target_cat not in categories:
                target_cat = next((c for c in ("CODED_COMM", "PROHIBITED_ACTIVITY", "ESCAPE") if c in categories), None)
            if not target_cat:
                continue
            kw_phrase = hit["keyword"]
            already = matched_by_cat.get(target_cat, [])
            if kw_phrase not in already:
                current_has_signal = True
                w = 0.72 if hit["priority"] in ("CRITICAL", "HIGH") else 0.56
                scores[target_cat] = scores.get(target_cat, 0.0) + w
                matched_by_cat.setdefault(target_cat, []).append(kw_phrase)
                matched_rules_by_cat.setdefault(target_cat, []).append({
                    "rule_id": hit["id"],
                    "phrase": kw_phrase,
                    "category_code": target_cat,
                    "rule_type": "CUSTOM_YAML",
                    "weight": w,
                    "language_code": language_code,
                    "version": config_version,
                    "source": hit["source"],
                })

        # Remove routine if no rule signals matched — check unusual/coded talk & ML baseline
        if not scores:
            unusual_hits = [m for m in UNUSUAL_TALK_MARKERS if m.lower() in combined_lower]
            has_multiword_unusual = any(" " in m for m in unusual_hits)
            if not hypothetical_marker and not reported_marker and (
                len(unusual_hits) >= 2
                or (len(unusual_hits) == 1 and (direct_marker is not None or has_multiword_unusual))
            ):
                unusual_marker = unusual_hits[0]
                fallback_code = next(
                    (c for c in ("CODED_COMM", "CONTRABAND", "THREAT", "ABUSE") if c in categories),
                    next((c for c in categories if c != "ROUTINE"), None),
                )
                if fallback_code is not None:
                    cat = categories[fallback_code]
                    expl = (
                        f"Why flagged: {cat.name} — matched {', '.join(unusual_hits[:3])}. "
                        "Requires human officer verification."
                    )
                    return ClassificationOutput(
                        category_code=fallback_code,
                        category_name=cat.name,
                        priority=cat.default_priority,
                        context_classification="DIRECT_INDICATOR",
                        confidence=None,
                        rule_match_strength=0.68,
                        explanation=expl,
                        matched_signals=unusual_hits[:3],
                        matched_rules=[
                            {
                                "rule_id": None,
                                "phrase": h,
                                "category_code": fallback_code,
                                "rule_type": "UNUSUAL_TALK_CUE",
                                "weight": 0.5,
                                "language_code": language_code,
                                "version": config_version,
                                "source": "contextual_cue",
                            }
                            for h in unusual_hits[:3]
                        ],
                        explanation_details={
                            "why_summary": expl,
                            "context_classification": "DIRECT_INDICATOR",
                            "context_reason": "Direct evasive or coded-talk cues detected without hypothetical or reported-speech framing.",
                            "context_cue": direct_marker or unusual_marker,
                            "rule_match_strength": 0.68,
                            "model_confidence": None,
                            "suppressed": False,
                        },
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
                        ml_conf = round(min(0.85, max(0.50, 0.55 + margin * 0.25)), 2)
                        expl = (
                            f"Preliminary offensive-language flag ({ml_label}, margin {margin}) from trained "
                            "DravidianCodeMix v2 model. Domain note: trained on YouTube comments — human verification required."
                        )
                        return ClassificationOutput(
                            category_code="ABUSE",
                            category_name=cat.name,
                            priority=cat.default_priority,
                            context_classification="DIRECT_INDICATOR",
                            confidence=ml_conf,
                            rule_match_strength=None,
                            explanation=expl,
                            matched_signals=[ml_label],
                            matched_rules=[
                                {
                                    "rule_id": None,
                                    "phrase": ml_label,
                                    "category_code": "ABUSE",
                                    "rule_type": "AUXILIARY_ML",
                                    "weight": ml_conf,
                                    "language_code": language_code,
                                    "version": config_version,
                                    "source": "auxiliary_ml",
                                }
                            ],
                            explanation_details={
                                "why_summary": expl,
                                "context_classification": "DIRECT_INDICATOR",
                                "context_reason": "Auxiliary ML classifier flagged offensive phrasing without hypothetical or reported-speech markers.",
                                "context_cue": ml_label,
                                "rule_match_strength": None,
                                "model_confidence": ml_conf,
                                "suppressed": False,
                            },
                            should_alert=True,
                            should_create_incident=False,
                            model_name="dcm-kn-en-charword-v2+rules",
                            config_version=config_version,
                            evidence_strength="AUXILIARY_ML_SCORE",
                        )

            routine_expl = "No configured threat, abuse, distress, or prohibited-activity indicators detected in segment."
            return ClassificationOutput(
                category_code="ROUTINE",
                category_name=categories["ROUTINE"].name if "ROUTINE" in categories else "Routine Communication",
                priority="INFO",
                context_classification="ROUTINE_CONTEXT",
                confidence=None,
                rule_match_strength=None,
                explanation=routine_expl,
                matched_signals=[],
                matched_rules=[],
                explanation_details={
                    "why_summary": routine_expl,
                    "context_classification": "ROUTINE_CONTEXT",
                    "context_reason": "Ordinary communication with no threat, contraband, escape, or coercion indicators.",
                    "context_cue": None,
                    "rule_match_strength": None,
                    "model_confidence": None,
                    "suppressed": False,
                },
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
        matched_rules = matched_rules_by_cat.get(best_code, [])

        # Apply contextual adjustment — crucial requirement from PS-7
        if hypothetical_marker:
            context_cls = "HYPOTHETICAL"
            adjusted_score = min(0.32, raw_score * 0.42)
            priority = "LOW"
            should_alert = False
            should_incident = False
            ev_strength = "SUPPRESSED_BY_CONTEXT"
            context_reason = f"Discussion appears hypothetical, negated, or fictional (cue: '{hypothetical_marker}')."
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
            context_reason = f"Phrase appears attributed to another speaker or news report (cue: '{reported_marker}')."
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
            # A single-word keyword alone must NOT raise an alert (highlight only);
            # require 2+ matched signals, or a multi-word high-severity phrase (>=0.78),
            # or a strong signal (>=0.55) paired with an actionability/plan cue.
            is_multiword_severe = len(matched) == 1 and " " in matched[0] and raw_score >= 0.78
            is_single_high_severity = len(matched) == 1 and raw_score >= 0.68
            total_rule_hits = sum(len(v) for k, v in matched_by_cat.items() if k != "ROUTINE")
            unusual_hits = [m for m in UNUSUAL_TALK_MARKERS if m.lower() in combined_lower]
            has_sufficient_evidence = (
                len(matched) >= 2
                or total_rule_hits >= 2
                or is_multiword_severe
                or is_single_high_severity
                or (direct_marker is not None and raw_score >= 0.55)
                or (len(matched) >= 1 and len(unusual_hits) >= 1 and raw_score >= 0.50)
            )
            should_alert = adjusted_score >= 0.54 and best_code != "ROUTINE" and has_sufficient_evidence
            should_incident = (
                should_alert
                and cat.auto_incident_enabled
                and PRIORITY_RANK.get(priority, 0) >= PRIORITY_RANK["MEDIUM"]
            )
            action_note = f" + cue '{direct_marker}'" if direct_marker else ""
            if should_alert:
                ev_strength = "RULE_MATCH_CONFIRMED"
                context_reason = (
                    f"Direct contextual indicator: {len(matched)} rule signal(s) matched"
                    + (f" with actionability cue '{direct_marker}'." if direct_marker else ".")
                )
                explanation = (
                    f"Why flagged: {cat.name} — matched {', '.join(matched[:4])}{action_note}. "
                    "Requires human verification."
                )
            else:
                ev_strength = "KEYWORD_HIGHLIGHT_ONLY"
                context_reason = "Single isolated keyword without threat or planning context; highlighted only without raising an alert."
                explanation = (
                    f"Keyword highlight only ({', '.join(matched[:3])}); "
                    "no threat or plan context — no alert raised."
                )

        rule_strength = round(adjusted_score, 2)
        explanation_details = {
            "why_summary": explanation,
            "context_classification": context_cls,
            "context_reason": context_reason,
            "context_cue": hypothetical_marker or reported_marker or direct_marker,
            "rule_match_strength": rule_strength,
            "model_confidence": None,
            "suppressed": ev_strength == "SUPPRESSED_BY_CONTEXT" and not should_alert,
        }
        if should_alert:
            from app.services.gemini_analyzer import analyze_context_with_gemini

            gemini_obs = analyze_context_with_gemini(text=text, db=db)
            if gemini_obs is not None:
                explanation_details["gemini_observation"] = gemini_obs.model_dump()

        return ClassificationOutput(
            category_code=best_code,
            category_name=cat.name,
            priority=priority,
            context_classification=context_cls,
            confidence=rule_strength,
            rule_match_strength=rule_strength,
            explanation=explanation,
            matched_signals=matched,
            matched_rules=matched_rules,
            explanation_details=explanation_details,
            should_alert=should_alert,
            should_create_incident=should_incident,
            model_name=self.MODEL_NAME,
            config_version=config_version,
            evidence_strength=ev_strength,
        )


def get_contextual_classifier() -> BaseContextualClassifier:
    return ContextualRulesClassifier()

