"""Idempotent baseline system schema seeding.

IMPORTANT:
- Contains ONLY system reference metadata: RBAC roles, detection categories,
  baseline multilingual rule lexicon, and default governance settings.
- Contains NO fabricated recordings, transcripts, alerts, incidents, audio
  sources, officers, prisoners, visitors, or hardcoded passwords.
- An optional initial administrator account is created ONLY when both
  BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD are explicitly supplied
  via environment variables. Otherwise, the first admin is created through the
  protected one-time /api/v1/auth/setup endpoint.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.entities import (
    DetectionCategory,
    DetectionConfigVersion,
    DetectionRule,
    Role,
    SystemSetting,
    User,
)
from app.services.audit import record_audit_event

ROLE_DEFINITIONS = [
    {
        "code": "SUPER_ADMIN",
        "name": "Super Administrator",
        "description": "Global platform configuration across all prisons, users, roles, and policies.",
        "permissions": ["*"],
    },
    {
        "code": "ADMIN",
        "name": "System Administrator",
        "description": "Full platform governance, user/role administration, detection rules, audio sources, and audit logs.",
        "permissions": ["*"],
    },
    {
        "code": "PRISON_ADMIN",
        "name": "Prison Administrator",
        "description": "Manage assigned prison, officers, prisoners, approved contacts, calling permissions, and audio sources.",
        "permissions": [
            "dashboard:view", "prisons:view", "prisoners:view", "prisoners:manage",
            "contacts:view", "contacts:manage", "recordings:view", "recordings:upload",
            "live:monitor", "alerts:view", "alerts:manage", "incidents:view",
            "incidents:manage", "evidence:view", "reports:view", "audit:view",
        ],
    },
    {
        "code": "RECORDS_OFFICER",
        "name": "Records Officer",
        "description": "Register and maintain prisoner records, block assignments, and approved contact requests.",
        "permissions": [
            "dashboard:view", "prisons:view", "prisoners:view", "prisoners:manage",
            "contacts:view", "contacts:manage",
        ],
    },
    {
        "code": "MONITORING_OFFICER",
        "name": "Monitoring Officer",
        "description": "Access authorised live audio monitoring and flagged conversation screening.",
        "permissions": [
            "dashboard:view", "prisons:view", "prisoners:view", "recordings:view",
            "recordings:upload", "live:monitor", "alerts:view", "alerts:manage",
            "evidence:view",
        ],
    },
    {
        "code": "CASE_OFFICER",
        "name": "Case Officer",
        "description": "Investigate and review assigned incidents and linked evidence.",
        "permissions": [
            "dashboard:view", "prisoners:view", "recordings:view",
            "alerts:view", "incidents:view", "incidents:manage", "evidence:view",
        ],
    },
    {
        "code": "SUPERVISOR",
        "name": "Senior Officer / Supervisor",
        "description": "Review alerts, escalate/close incidents, monitor live streams, access evidence, and generate reports.",
        "permissions": [
            "dashboard:view", "prisons:view", "prisoners:view", "contacts:view",
            "recordings:view", "recordings:upload", "live:monitor",
            "alerts:view", "alerts:manage", "incidents:view", "incidents:manage",
            "evidence:view", "reports:view", "audit:view",
        ],
    },
    {
        "code": "OFFICER",
        "name": "Reviewing Officer",
        "description": "Inspect assigned recordings, review transcripts, acknowledge alerts, and submit officer remarks.",
        "permissions": [
            "dashboard:view", "prisoners:view", "recordings:view", "recordings:upload",
            "live:monitor", "alerts:view", "alerts:manage", "incidents:view",
            "evidence:view", "reports:view",
        ],
    },
    {
        "code": "AUDITOR",
        "name": "Compliance Auditor",
        "description": "Read-only access to reports, transcripts, incident records, prisoner history, and audit trails.",
        "permissions": [
            "dashboard:view", "prisons:view", "prisoners:view", "recordings:view",
            "alerts:view", "incidents:view", "reports:view", "audit:view",
        ],
    },
]

CATEGORY_DEFINITIONS = [
    ("THREAT", "Threatening Communication", "Direct or implied threats of harm against individuals, staff, or property.", "CRITICAL", True, 1),
    ("VIOLENCE", "Possible Violence-Related Communication", "Statements suggesting planned physical assault, fighting, or weapons.", "CRITICAL", True, 2),
    ("ESCAPE", "Possible Escape-Related Discussion", "References to breaching perimeter, bypassing locks, or coordinating flight.", "CRITICAL", True, 3),
    ("EMERGENCY_DISTRESS", "Emergency & Distress Communication", "Calls indicating medical emergency, self-harm risk, or urgent help needed.", "HIGH", True, 4),
    ("INTIMIDATION", "Intimidation & Coercion", "Extortion, pressure, witness tampering, or coercive demands.", "HIGH", True, 5),
    ("PROHIBITED_ACTIVITY", "Possible Prohibited-Activity Discussion", "Potential contraband smuggling, unauthorised devices, or prohibited coordination.", "HIGH", True, 6),
    ("ABUSE", "Abusive or Offensive Language", "Sustained severe abusive, hostile, or harassing language.", "MEDIUM", False, 7),
    ("ROUTINE", "Routine Communication", "Ordinary personal, family, administrative, or legal conversation.", "INFO", False, 8),
]

RULE_DEFINITIONS = [
    ("THREAT", "en", "i will kill", 0.85),
    ("THREAT", "en", "will hurt you", 0.72),
    ("THREAT", "en", "finish him", 0.70),
    ("THREAT", "en", "break his legs", 0.78),
    ("THREAT", "en", "you will regret", 0.58),
    ("THREAT", "kn", "ಕೊಲ್ಲುತ್ತೇನೆ", 0.85),
    ("THREAT", "kn", "ನೋಡಿಕೊಳ್ಳುತ್ತೇನೆ", 0.62),
    ("THREAT", "kn-en", "kill maadtini", 0.82),
    ("THREAT", "hi", "जान से मार", 0.85),
    ("THREAT", "hi", "छोडूंगा नहीं", 0.70),
    ("THREAT", "hi-en", "maar dunga", 0.78),
    ("VIOLENCE", "en", "attack him", 0.76),
    ("VIOLENCE", "en", "bring the blade", 0.86),
    ("VIOLENCE", "en", "fight in the yard", 0.72),
    ("VIOLENCE", "en", "beat him up", 0.74),
    ("VIOLENCE", "kn", "ಹೊಡೆಯಬೇಕು", 0.70),
    ("VIOLENCE", "hi", "हमला करना", 0.78),
    ("ESCAPE", "en", "jump the wall", 0.84),
    ("ESCAPE", "en", "break out", 0.80),
    ("ESCAPE", "en", "duplicate key", 0.82),
    ("ESCAPE", "en", "blind spot", 0.68),
    ("ESCAPE", "kn", "ಗೋಡೆ ಹಾರಿ", 0.84),
    ("ESCAPE", "kn", "ತಪ್ಪಿಸಿಕೊಳ್ಳ", 0.84),
    ("ESCAPE", "kn", "ಪಾರಾಗ", 0.78),
    ("ESCAPE", "kn", "ಓಡಿ ಹೋಗ", 0.74),
    ("ESCAPE", "kn-en", "escape aagoke", 0.82),
    ("ESCAPE", "kn-en", "escape aagtini", 0.82),
    ("ESCAPE", "hi", "दीवार फांद", 0.84),
    ("ESCAPE", "hi-en", "bhag jaana", 0.76),
    ("EMERGENCY_DISTRESS", "en", "chest pain", 0.82),
    ("EMERGENCY_DISTRESS", "en", "cannot breathe", 0.88),
    ("EMERGENCY_DISTRESS", "en", "need a doctor", 0.72),
    ("EMERGENCY_DISTRESS", "en", "hurt myself", 0.90),
    ("EMERGENCY_DISTRESS", "en", "bleeding badly", 0.86),
    ("EMERGENCY_DISTRESS", "kn", "ಸಹಾಯ ಮಾಡಿ", 0.76),
    ("EMERGENCY_DISTRESS", "hi", "मदद चाहिए", 0.76),
    ("INTIMIDATION", "en", "pay us money", 0.68),
    ("INTIMIDATION", "en", "change your statement", 0.78),
    ("INTIMIDATION", "en", "keep your mouth shut", 0.72),
    ("INTIMIDATION", "en", "know where your family lives", 0.88),
    ("INTIMIDATION", "hi-en", "statement badal", 0.76),
    ("PROHIBITED_ACTIVITY", "en", "smuggle", 0.78),
    ("PROHIBITED_ACTIVITY", "en", "sim card", 0.72),
    ("PROHIBITED_ACTIVITY", "en", "hide the phone", 0.76),
    ("PROHIBITED_ACTIVITY", "en", "contraband", 0.80),
    ("PROHIBITED_ACTIVITY", "en", "packet inside", 0.66),
    ("PROHIBITED_ACTIVITY", "kn-en", "phone hide maadu", 0.76),
    ("PROHIBITED_ACTIVITY", "hi-en", "sim andar", 0.74),
    ("ABUSE", "en", "shut up idiot", 0.60),
    ("ABUSE", "en", "useless bastard", 0.68),
    ("ABUSE", "en", "you fool", 0.55),
    ("ABUSE", "kn", "ಮೂರ್ಖ", 0.58),
    # Broad single/short spoken indicators (contextual guard still suppresses hypothetical/reported speech)
    ("THREAT", "en", "kill", 0.55),
    ("THREAT", "en", "murder", 0.72),
    ("THREAT", "en", "destroy you", 0.68),
    ("THREAT", "en", "shoot", 0.65),
    ("VIOLENCE", "en", "stab", 0.75),
    ("VIOLENCE", "en", "knife", 0.62),
    ("VIOLENCE", "en", "gun", 0.62),
    ("VIOLENCE", "en", "bomb", 0.78),
    ("VIOLENCE", "en", "weapon", 0.62),
    ("VIOLENCE", "en", "weapons", 0.68),
    ("VIOLENCE", "en", "attack", 0.58),
    ("ESCAPE", "en", "escape", 0.60),
    ("ESCAPE", "en", "escape from jail", 0.88),
    ("ESCAPE", "en", "jump from wall", 0.84),
    ("ESCAPE", "en", "get out of jail", 0.82),
    ("PROHIBITED_ACTIVITY", "en", "drugs", 0.68),
    ("PROHIBITED_ACTIVITY", "en", "weed", 0.65),
    ("PROHIBITED_ACTIVITY", "en", "ganja", 0.70),
    ("ABUSE", "en", "idiot", 0.52),
    ("ABUSE", "en", "bastard", 0.60),
    ("ABUSE", "en", "stupid", 0.45),
    ("ABUSE", "en", "fuck", 0.62),
    ("ABUSE", "en", "fucking", 0.62),
    ("ABUSE", "en", "shit", 0.48),
    ("ABUSE", "en", "bitch", 0.60),
    ("ABUSE", "en", "asshole", 0.62),
    # Multilingual Keyword Dataset (50 entries x 3 languages = 150 forms)
    # 1. Prison & escape-related
    ("ESCAPE", "en", "escape", 0.62),
    ("ESCAPE", "kn", "ತಪ್ಪಿಸಿಕೊಳ್ಳು", 0.84),
    ("ESCAPE", "ta", "தப்பித்தல்", 0.84),
    ("ESCAPE", "en", "prison", 0.45),
    ("ESCAPE", "kn", "ಜೈಲು", 0.55),
    ("ESCAPE", "ta", "சிறை", 0.55),
    ("ESCAPE", "en", "jail", 0.45),
    ("ESCAPE", "kn", "ಕಾರಾಗೃಹ", 0.55),
    ("ESCAPE", "ta", "சிறைச்சாலை", 0.55),
    ("ESCAPE", "en", "run away", 0.72),
    ("ESCAPE", "kn", "ಓಡಿಹೋಗು", 0.76),
    ("ESCAPE", "ta", "ஓடிப்போ", 0.76),
    ("ESCAPE", "en", "break out", 0.80),
    ("ESCAPE", "kn", "ಹೊರಬಂದು ತಪ್ಪಿಸಿಕೊಳ್ಳು", 0.86),
    ("ESCAPE", "ta", "தப்பித்து வெளியேறு", 0.86),
    ("ESCAPE", "en", "prisoner", 0.42),
    ("ESCAPE", "kn", "ಕೈದಿ", 0.50),
    ("ESCAPE", "ta", "கைதி", 0.50),
    ("ESCAPE", "en", "guard", 0.42),
    ("ESCAPE", "kn", "ಕಾವಲುಗಾರ", 0.50),
    ("ESCAPE", "ta", "காவலர்", 0.50),
    ("ESCAPE", "en", "security", 0.42),
    ("ESCAPE", "kn", "ಭದ್ರತೆ", 0.50),
    ("ESCAPE", "ta", "பாதுகாப்பு", 0.50),
    ("ESCAPE", "en", "prison gate", 0.62),
    ("ESCAPE", "kn", "ಜೈಲಿನ ಬಾಗಿಲು", 0.65),
    ("ESCAPE", "ta", "சிறைக் கதவு", 0.65),
    ("ESCAPE", "en", "cell", 0.42),
    ("ESCAPE", "kn", "ಸೆಲ್", 0.48),
    ("ESCAPE", "ta", "சிறைக்கூடம்", 0.55),
    # 2. Computer & technology
    ("PROHIBITED_ACTIVITY", "en", "computer", 0.45),
    ("PROHIBITED_ACTIVITY", "kn", "ಕಂಪ್ಯೂಟರ್", 0.50),
    ("PROHIBITED_ACTIVITY", "ta", "கணினி", 0.50),
    ("PROHIBITED_ACTIVITY", "en", "laptop", 0.55),
    ("PROHIBITED_ACTIVITY", "kn", "ಲ್ಯಾಪ್‌ಟಾಪ್", 0.58),
    ("PROHIBITED_ACTIVITY", "ta", "மடிக்கணினி", 0.58),
    ("PROHIBITED_ACTIVITY", "en", "keyboard", 0.45),
    ("PROHIBITED_ACTIVITY", "kn", "ಕೀಬೋರ್ಡ್", 0.50),
    ("PROHIBITED_ACTIVITY", "ta", "விசைப்பலகை", 0.50),
    ("PROHIBITED_ACTIVITY", "en", "password", 0.62),
    ("PROHIBITED_ACTIVITY", "kn", "ಗುಪ್ತಪದ", 0.65),
    ("PROHIBITED_ACTIVITY", "ta", "கடவுச்சொல்", 0.65),
    ("PROHIBITED_ACTIVITY", "en", "login", 0.52),
    ("PROHIBITED_ACTIVITY", "kn", "ಲಾಗಿನ್", 0.55),
    ("PROHIBITED_ACTIVITY", "ta", "உள்நுழைவு", 0.55),
    ("PROHIBITED_ACTIVITY", "en", "network", 0.48),
    ("PROHIBITED_ACTIVITY", "kn", "ಜಾಲಬಂಧ", 0.52),
    ("PROHIBITED_ACTIVITY", "ta", "பிணையம்", 0.52),
    ("PROHIBITED_ACTIVITY", "en", "internet", 0.52),
    ("PROHIBITED_ACTIVITY", "kn", "ಅಂತರ್ಜಾಲ", 0.55),
    ("PROHIBITED_ACTIVITY", "ta", "இணையம்", 0.55),
    ("PROHIBITED_ACTIVITY", "en", "server", 0.48),
    ("PROHIBITED_ACTIVITY", "kn", "ಸರ್ವರ್", 0.52),
    ("PROHIBITED_ACTIVITY", "ta", "சேவையகம்", 0.52),
    ("PROHIBITED_ACTIVITY", "en", "database", 0.48),
    ("PROHIBITED_ACTIVITY", "kn", "ದತ್ತಸಂಚಯ", 0.52),
    ("PROHIBITED_ACTIVITY", "ta", "தரவுத்தளம்", 0.52),
    ("PROHIBITED_ACTIVITY", "en", "file", 0.42),
    ("PROHIBITED_ACTIVITY", "kn", "ಕಡತ", 0.48),
    ("PROHIBITED_ACTIVITY", "ta", "கோப்பு", 0.48),
    # 3. GPS & location
    ("ESCAPE", "en", "gps", 0.62),
    ("ESCAPE", "kn", "ಜಿಪಿಎಸ್", 0.65),
    ("ESCAPE", "ta", "ஜிபிஎஸ்", 0.65),
    ("ESCAPE", "en", "latitude", 0.58),
    ("ESCAPE", "kn", "ಅಕ್ಷಾಂಶ", 0.62),
    ("ESCAPE", "ta", "அட்சரேகை", 0.62),
    ("ESCAPE", "en", "longitude", 0.58),
    ("ESCAPE", "kn", "ರೇಖಾಂಶ", 0.62),
    ("ESCAPE", "ta", "தீர்க்கரேகை", 0.62),
    ("ESCAPE", "en", "coordinates", 0.62),
    ("ESCAPE", "kn", "ನಿರ್ದೇಶಾಂಕಗಳು", 0.65),
    ("ESCAPE", "ta", "ஆயத்தொலைவுகள்", 0.65),
    ("ESCAPE", "en", "location", 0.48),
    ("ESCAPE", "kn", "ಸ್ಥಳ", 0.50),
    ("ESCAPE", "ta", "இடம்", 0.50),
    ("ESCAPE", "en", "map", 0.48),
    ("ESCAPE", "kn", "ನಕ್ಷೆ", 0.50),
    ("ESCAPE", "ta", "வரைபடம்", 0.50),
    ("ESCAPE", "en", "location pin", 0.65),
    ("ESCAPE", "kn", "ಸ್ಥಳದ ಗುರುತು", 0.68),
    ("ESCAPE", "ta", "இடக் குறியீடு", 0.68),
    ("ESCAPE", "en", "tracking", 0.58),
    ("ESCAPE", "kn", "ಪತ್ತೆಹಚ್ಚುವಿಕೆ", 0.62),
    ("ESCAPE", "ta", "கண்காணிப்பு", 0.62),
    ("ESCAPE", "en", "gps signal", 0.68),
    ("ESCAPE", "kn", "ಜಿಪಿಎಸ್ ಸಂಕೇತ", 0.70),
    ("ESCAPE", "ta", "ஜிபிஎஸ் சமிக்ஞை", 0.70),
    ("ESCAPE", "en", "route", 0.55),
    ("ESCAPE", "kn", "ಮಾರ್ಗ", 0.58),
    ("ESCAPE", "ta", "பாதை", 0.58),
    # 4. Security & access
    ("ESCAPE", "en", "camera", 0.52),
    ("ESCAPE", "kn", "ಕ್ಯಾಮೆರಾ", 0.55),
    ("ESCAPE", "ta", "கேமரா", 0.55),
    ("ESCAPE", "en", "cctv", 0.62),
    ("ESCAPE", "kn", "ಸಿಸಿಟಿವಿ", 0.65),
    ("ESCAPE", "ta", "சிசிடிவி", 0.65),
    ("ESCAPE", "en", "alarm", 0.62),
    ("ESCAPE", "kn", "ಎಚ್ಚರಿಕೆ ಗಂಟೆ", 0.65),
    ("ESCAPE", "ta", "எச்சரிக்கை மணி", 0.65),
    ("ESCAPE", "en", "door", 0.42),
    ("ESCAPE", "kn", "ಬಾಗಿಲು", 0.48),
    ("ESCAPE", "ta", "கதவு", 0.48),
    ("ESCAPE", "en", "lock", 0.50),
    ("ESCAPE", "kn", "ಬೀಗ", 0.55),
    ("ESCAPE", "ta", "பூட்டு", 0.55),
    ("ESCAPE", "en", "unlock", 0.65),
    ("ESCAPE", "kn", "ಬೀಗ ತೆರೆಯು", 0.68),
    ("ESCAPE", "ta", "பூட்டைத் திற", 0.68),
    ("ESCAPE", "en", "key", 0.52),
    ("ESCAPE", "kn", "ಕೀಲಿ", 0.55),
    ("ESCAPE", "ta", "சாவி", 0.55),
    ("ESCAPE", "en", "access", 0.52),
    ("ESCAPE", "kn", "ಪ್ರವೇಶ", 0.55),
    ("ESCAPE", "ta", "ಅணுகல்", 0.55),
    ("ESCAPE", "en", "fingerprint", 0.58),
    ("ESCAPE", "kn", "ಬೆರಳಚ್ಚು", 0.60),
    ("ESCAPE", "ta", "கைரேகை", 0.60),
    ("ESCAPE", "en", "identification", 0.48),
    ("ESCAPE", "kn", "ಗುರುತಿಸುವಿಕೆ", 0.52),
    ("ESCAPE", "ta", "அடையாளம்", 0.52),
    # 5. Communication
    ("PROHIBITED_ACTIVITY", "en", "call", 0.42),
    ("PROHIBITED_ACTIVITY", "kn", "ಕರೆ", 0.48),
    ("PROHIBITED_ACTIVITY", "ta", "அழைப்பு", 0.48),
    ("PROHIBITED_ACTIVITY", "en", "message", 0.45),
    ("PROHIBITED_ACTIVITY", "kn", "ಸಂದೇಶ", 0.50),
    ("PROHIBITED_ACTIVITY", "ta", "செய்தி", 0.50),
    ("PROHIBITED_ACTIVITY", "en", "phone", 0.58),
    ("PROHIBITED_ACTIVITY", "kn", "ದೂರವಾಣಿ", 0.60),
    ("PROHIBITED_ACTIVITY", "ta", "தொಲೆபேசி", 0.60),
    ("PROHIBITED_ACTIVITY", "en", "contact", 0.45),
    ("PROHIBITED_ACTIVITY", "kn", "ಸಂಪರ್ಕ", 0.50),
    ("PROHIBITED_ACTIVITY", "ta", "தொடர்பு", 0.50),
    ("PROHIBITED_ACTIVITY", "en", "radio", 0.55),
    ("PROHIBITED_ACTIVITY", "kn", "ರೇಡಿಯೋ", 0.58),
    ("PROHIBITED_ACTIVITY", "ta", "வானொலி", 0.58),
    ("PROHIBITED_ACTIVITY", "en", "signal", 0.55),
    ("PROHIBITED_ACTIVITY", "kn", "ಸಂಕೇತ", 0.58),
    ("PROHIBITED_ACTIVITY", "ta", "சமிக்ஞை", 0.58),
    ("PROHIBITED_ACTIVITY", "en", "secret", 0.65),
    ("PROHIBITED_ACTIVITY", "kn", "ರಹಸ್ಯ", 0.68),
    ("PROHIBITED_ACTIVITY", "ta", "ரகசியம்", 0.68),
    ("PROHIBITED_ACTIVITY", "en", "meeting", 0.48),
    ("PROHIBITED_ACTIVITY", "kn", "ಸಭೆ", 0.52),
    ("PROHIBITED_ACTIVITY", "ta", "சந்திப்பு", 0.52),
    ("EMERGENCY_DISTRESS", "en", "help", 0.55),
    ("EMERGENCY_DISTRESS", "kn", "ಸಹಾಯ", 0.62),
    ("EMERGENCY_DISTRESS", "ta", "உதவி", 0.62),
    ("EMERGENCY_DISTRESS", "en", "emergency", 0.75),
    ("EMERGENCY_DISTRESS", "kn", "ತುರ್ತು ಪರಿಸ್ಥಿತಿ", 0.78),
    ("EMERGENCY_DISTRESS", "ta", "ಅவசரநிலை", 0.78),
]


def seed_database(db: Session) -> None:
    """Idempotently initialize RBAC roles, detection taxonomy, rules, and settings only."""
    settings = get_settings()

    # 1. Roles
    role_map: dict[str, Role] = {}
    for item in ROLE_DEFINITIONS:
        role = db.query(Role).filter(Role.code == item["code"]).first()
        if not role:
            role = Role(
                code=item["code"],
                name=item["name"],
                description=item["description"],
                permissions=item["permissions"],
                is_system=True,
            )
            db.add(role)
            db.flush()
        role_map[item["code"]] = role

    # 2. Optional env-provided bootstrap admin ONLY (zero hardcoded credentials)
    if (
        settings.bootstrap_admin_email
        and settings.bootstrap_admin_password
        and db.query(User).count() == 0
    ):
        email = settings.bootstrap_admin_email.lower().strip()
        admin = User(
            email=email,
            full_name=settings.bootstrap_admin_name,
            facility="Unassigned",
            password_hash=hash_password(settings.bootstrap_admin_password),
            role_id=role_map["ADMIN"].id,
            is_active=True,
        )
        db.add(admin)
        db.flush()
        record_audit_event(
            db,
            action="BOOTSTRAP_ADMIN_CREATED",
            resource_type="USER",
            resource_id=admin.id,
            details={"email": email},
        )

    # 3. Detection Categories
    for code, name, desc, prio, auto_inc, order in CATEGORY_DEFINITIONS:
        if not db.query(DetectionCategory).filter(DetectionCategory.code == code).first():
            db.add(
                DetectionCategory(
                    code=code,
                    name=name,
                    description=desc,
                    default_priority=prio,
                    auto_incident_enabled=auto_inc,
                    is_enabled=True,
                    sort_order=order,
                )
            )
    db.flush()

    # 4. Versioned Config & Baseline Multilingual Rules (idempotent upsert)
    if db.query(DetectionConfigVersion).count() == 0:
        db.add(
            DetectionConfigVersion(
                version_number=1,
                summary="Initial baseline multilingual rule dictionary (EN / KN / HI / TA / Code-Mixed)",
            )
        )
    existing_rules = {
        (r.category_code, r.language_code, r.phrase.lower())
        for r in db.query(DetectionRule).all()
    }
    for cat_code, lang_code, phrase, weight in RULE_DEFINITIONS:
        key = (cat_code, lang_code, phrase.lower())
        if key not in existing_rules:
            existing_rules.add(key)
            db.add(
                DetectionRule(
                    category_code=cat_code,
                    language_code=lang_code,
                    phrase=phrase,
                    rule_type="INDICATOR_PHRASE",
                    weight=weight,
                    requires_context=True,
                    is_enabled=True,
                    version=1,
                )
            )
    db.flush()

    # 5. Default System Settings
    default_settings = [
        ("retention_policy", {"default_days": 365, "auto_purge_enabled": False}, "Default retention duration for protected recordings."),
        ("supported_languages", {"codes": ["kn", "en", "hi", "kn-en", "hi-en", "kn-hi-en"]}, "Enabled multilingual segment identification targets."),
        ("alert_policy", {"require_human_verification": True, "auto_incident_min_priority": "MEDIUM"}, "Alert generation and mandatory human review rules."),
        ("privacy_guardrails", {"voice_id_as_proof": False, "covert_interception_allowed": False}, "Non-negotiable legal and ethical compliance guardrails."),
    ]
    for key, val, desc in default_settings:
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value=val, description=desc))

    db.commit()
