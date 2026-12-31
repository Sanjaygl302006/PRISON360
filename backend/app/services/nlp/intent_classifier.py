"""Conversational intent classifier for human-reviewed transcript understanding."""

from __future__ import annotations


def classify_intent(
    text: str,
    *,
    is_question: bool,
    is_conditional: bool,
    reported_speech: bool,
    hypothetical_expression: bool,
) -> str:
    lowered = (text or "").strip().lower()
    if len(lowered) < 3:
        return "UNCLEAR"
    if reported_speech:
        return "REPORTED_SPEECH"
    if hypothetical_expression or is_conditional:
        return "HYPOTHETICAL_DISCUSSION"
    if any(w in lowered for w in ("thank", "thanks", "ಧನ್ಯವಾದ", "धन्यवाद", "शुक्रिया", "நன்றி", "ధన్యవాదాలు", "നന്ദി")):
        return "THANKS"
    if any(w in lowered for w in ("sorry", "apologize", "ಕ್ಷಮಿಸಿ", "माफ़")):
        return "APOLOGY"
    if any(w in lowered for w in ("family", "mother", "father", "brother", "sister", "children", "wife", "husband", "ಕುಟುಂಬ", "परिवार")):
        return "FAMILY_DISCUSSION"
    if any(w in lowered for w in ("doctor", "hospital", "medicine", "health", "sick", "pain", "ಆರೋಗ್ಯ", "स्वास्थ्य")):
        return "HEALTH_OR_WELLBEING_DISCUSSION"
    if any(w in lowered for w in ("can you", "could you", "please", "help me", "ದಯವಿಟ್ಟು", "कृपया")):
        return "REQUEST"
    if is_question:
        return "QUESTION"
    if any(w in lowered for w in ("tired of", "waiting", "broken", "delay", "problem with", "complaint")):
        return "COMPLAINT"
    if any(w in lowered for w in ("don't worry", "everything will be", "take care", "safe")):
        return "REASSURANCE"
    if any(w in lowered for w in ("tomorrow", "next week", "morning", "schedule", "visit")):
        return "ROUTINE_PLANNING"
    if any(w in lowered for w in ("i am ", "i'm ", "today", "feeling")):
        return "PERSONAL_UPDATE"
    return "GENERAL_CONVERSATION"
