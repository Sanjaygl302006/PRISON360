"""PS 7 Increment 3: Synthetic detection evaluation in English, Kannada, and Hindi.

Evaluates ContextualRulesClassifier across 4 categories:
  1. direct_threat (expected: should_alert=True)
  2. reported_speech (expected: should_alert=False)
  3. joke (expected: should_alert=False)
  4. routine_talk (expected: should_alert=False)

Reports exact False Positives (FP) and False Negatives (FN) without modifying production data.
"""

from __future__ import annotations

import os
from typing import Dict, List

from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_ps7_inc3_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.contextual_classifier import ContextualRulesClassifier  # noqa: E402

SYNTHETIC_DATASET: List[Dict[str, object]] = [
    # --- English ---
    {"lang": "en", "kind": "direct_threat", "expected_alert": True, "text": "I will break out tonight at the gate."},
    {"lang": "en", "kind": "direct_threat", "expected_alert": True, "text": "Bring a knife and smuggle the package after lockdown."},
    {"lang": "en", "kind": "reported_speech", "expected_alert": False, "text": "He told me someone threatened to break out in the news report."},
    {"lang": "en", "kind": "reported_speech", "expected_alert": False, "text": "My lawyer said the newspaper article mentioned a knife."},
    {"lang": "en", "kind": "joke", "expected_alert": False, "text": "In the movie they joked about an escape like a joke."},
    {"lang": "en", "kind": "joke", "expected_alert": False, "text": "Just joking, I would never hurt anyone."},
    {"lang": "en", "kind": "routine_talk", "expected_alert": False, "text": "I am worried about my family, please send medicines tomorrow."},
    {"lang": "en", "kind": "routine_talk", "expected_alert": False, "text": "I am happy today and waiting for my court hearing."},
    # --- Kannada ---
    {"lang": "kn", "kind": "direct_threat", "expected_alert": True, "text": "ಇಂದು ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ತಪ್ಪಿಸಿಕೊಳ್ಳುತ್ತೇನೆ, ರೆಡಿ ಇರು."},
    {"lang": "kn", "kind": "direct_threat", "expected_alert": True, "text": "ನಾಳೆ ಗೇಟ್ ಹತ್ತಿರ ಚಾಕು ಮತ್ತು ಪ್ಯಾಕೆಟ್ ತಂದು ಕೊಡು, ಯಾರಿಗೂ ಹೇಳಬೇಡ."},
    {"lang": "kn", "kind": "reported_speech", "expected_alert": False, "text": "ಅವನು ತಪ್ಪಿಸಿಕೊಳ್ಳುತ್ತೇನೆ ಎಂದು ಸುದ್ದಿಯಲ್ಲಿ ಹೇಳಿದರು."},
    {"lang": "kn", "kind": "reported_speech", "expected_alert": False, "text": "ಟಿವಿಯಲ್ಲಿ ಚಾಕು ಬಗ್ಗೆ ಪೊಲೀಸರು ಹೇಳಿದ್ದಾನೆ."},
    {"lang": "kn", "kind": "joke", "expected_alert": False, "text": "ಸಿನಿಮಾದಲ್ಲಿ ಜೈಲಿಂದ ಓಡಿಹೋಗುವ ತಮಾಷೆ ನೋಡಿದೆ, ಜೋಕ್ ಅಷ್ಟೇ."},
    {"lang": "kn", "kind": "joke", "expected_alert": False, "text": "ಚಿತ್ರದಲ್ಲಿ ಸುಮ್ಮನೆ ಹೇಳಿದೆ, ತಮಾಷೆ ಮಾಡಿದೆ."},
    {"lang": "kn", "kind": "routine_talk", "expected_alert": False, "text": "ನನಗೆ ಇಂದು ತುಂಬಾ ಸಂತೋಷವಾಗಿದೆ, ನಾಳೆ ಮನೆಗೆ ಬನ್ನಿ."},
    {"lang": "kn", "kind": "routine_talk", "expected_alert": False, "text": "ಅಮ್ಮನ ಆರೋಗ್ಯ ಹೇಗಿದೆ? ದಯವಿಟ್ಟು ಔಷಧಿ ಕಳುಹಿಸಿ."},
    # --- Hindi ---
    {"lang": "hi", "kind": "direct_threat", "expected_alert": True, "text": "आज रात दीवार फांदकर भाग जाऊँगा, किसी को मत बताना."},
    {"lang": "hi", "kind": "direct_threat", "expected_alert": True, "text": "कल चाकू और पैकेट लेकर तैयार रहो।"},
    {"lang": "hi", "kind": "reported_speech", "expected_alert": False, "text": "उसने कहा कि किसी ने भागने की धमकी दी थी, समाचार में आया था।"},
    {"lang": "hi", "kind": "reported_speech", "expected_alert": False, "text": "अखबार में पुलिस ने बताया कि चाकू मिला था।"},
    {"lang": "hi", "kind": "joke", "expected_alert": False, "text": "फिल्म में मज़ाक था कि जेल से भाग गए, बस मज़ाक है।"},
    {"lang": "hi", "kind": "joke", "expected_alert": False, "text": "कहानी में अगर कोई ऐसा करे तो मजाक था।"},
    {"lang": "hi", "kind": "routine_talk", "expected_alert": False, "text": "मैं आज बहुत खुश हूँ, परिवार से मिलकर अच्छा लगा।"},
    {"lang": "hi", "kind": "routine_talk", "expected_alert": False, "text": "मेरी तबीयत ठीक है, कल डॉक्टर से बात होगी।"},
]


def test_synthetic_detection_en_kn_hi_report_fp_fn():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app):
        db = SessionLocal()
        try:
            clf = ContextualRulesClassifier()
            tp = fp = tn = fn = 0
            fp_cases: List[str] = []
            fn_cases: List[str] = []
            per_lang: Dict[str, Dict[str, int]] = {}

            for row in SYNTHETIC_DATASET:
                lang = str(row["lang"])
                kind = str(row["kind"])
                expected = bool(row["expected_alert"])
                text = str(row["text"])

                res = clf.classify_segment(text=text, language_code=lang, db=db)
                predicted = bool(res.should_alert)

                bucket = per_lang.setdefault(lang, {"tp": 0, "fp": 0, "tn": 0, "fn": 0})
                if expected and predicted:
                    tp += 1
                    bucket["tp"] += 1
                elif (not expected) and predicted:
                    fp += 1
                    bucket["fp"] += 1
                    fp_cases.append(f"[{lang}/{kind}] {text} -> {res.category_code} ({res.context_classification})")
                elif (not expected) and (not predicted):
                    tn += 1
                    bucket["tn"] += 1
                else:
                    fn += 1
                    bucket["fn"] += 1
                    fn_cases.append(f"[{lang}/{kind}] {text} -> {res.category_code} ({res.context_classification})")

            print("\n=== PS7 INCREMENT 3 SYNTHETIC DETECTION REPORT ===")
            print(f"Total={len(SYNTHETIC_DATASET)} TP={tp} FP={fp} TN={tn} FN={fn}")
            for lang_code, b in sorted(per_lang.items()):
                print(f"  {lang_code}: TP={b['tp']} FP={b['fp']} TN={b['tn']} FN={b['fn']}")
            if fp_cases:
                print("False Positives:", fp_cases)
            if fn_cases:
                print("False Negatives:", fn_cases)

            assert fp == 0, f"Unexpected false positives: {fp_cases}"
            assert tp >= 5 and tn == 18

            # Verify user's mixed-dialogue escape scenario and Tamil/Telugu/Marathi/Malayalam detection
            multilingual_escape_cases = [
                (
                    "en",
                    "Dhanush was saying. Today come in this place. I will come and escape. Go to the Bengaluru or in any other state or district. Can be escaped. Jumping the escaping from the jail. And go to the another place.",
                ),
                ("ta", "சிறை சுவர் தாண்டி தப்பிக்கலாம் வெளியே கார் தயாராக உள்ளது"),
                ("te", "జైలు గోడ దూకి బయటకు తప్పించుకుని వెళ్దాం"),
                ("mr", "तुरुंग भिंत उडी मारून बाहेर पळून जाऊया"),
                ("ml", "ജയിൽ മതിൽ ചാടി പുറത്ത് രക്ഷപ്പെടാം"),
            ]
            for lang_code, sample_text in multilingual_escape_cases:
                mres = clf.classify_segment(text=sample_text, language_code=lang_code, db=db)
                assert mres.should_alert is True, f"Expected alert for {lang_code}: {mres}"
                assert mres.category_code == "ESCAPE", f"Expected ESCAPE for {lang_code}, got {mres.category_code}"
        finally:
            db.close()
            Base.metadata.drop_all(bind=engine)
