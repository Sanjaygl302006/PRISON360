"""Configurable YAML custom keyword loader, validator, matcher, and versioned CRUD."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import DetectionConfigVersion, User
from app.services.audit import record_audit_event

SUPPORTED_CUSTOM_CATEGORIES = {
    "HIGH_PRIORITY": {"priority": "CRITICAL", "mapped_category_code": "ESCAPE"},
    "SUSPICIOUS_COMMUNICATION": {"priority": "HIGH", "mapped_category_code": "CODED_COMM"},
    "CONTRABAND_REFERENCES": {"priority": "HIGH", "mapped_category_code": "PROHIBITED_ACTIVITY"},
    "COORDINATION_REFERENCES": {"priority": "MEDIUM", "mapped_category_code": "COORDINATED_ACTIVITY"},
    "GENERAL_REVIEW": {"priority": "LOW", "mapped_category_code": "GENERAL_REVIEW"},
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "case_insensitive": True,
    "enable_phrase_matching": True,
    "enable_transliteration": True,
    "enable_spelling_variations": True,
    "require_context_analysis": True,
    "preserve_original_transcript": True,
    "human_review_required": True,
}


def _yaml_path() -> Path:
    return Path(get_settings().custom_keywords_path)


def validate_custom_keywords_config(data: Any) -> Dict[str, Any]:
    """Validate YAML structure, supported categories, non-empty keywords, and duplicates."""
    if not isinstance(data, dict):
        raise ValueError("Custom keywords YAML root must be a mapping.")
    categories = data.get("categories")
    if not isinstance(categories, dict) or not categories:
        raise ValueError("Custom keywords YAML must define a non-empty 'categories' mapping.")

    seen_global: set[str] = set()
    cleaned_cats: Dict[str, Dict[str, Any]] = {}
    for cat_name, cat_body in categories.items():
        if cat_name not in SUPPORTED_CUSTOM_CATEGORIES:
            raise ValueError(f"Unsupported keyword category: '{cat_name}'.")
        if not isinstance(cat_body, dict):
            raise ValueError(f"Category '{cat_name}' must be a mapping.")
        enabled = bool(cat_body.get("enabled", True))
        raw_kws = cat_body.get("keywords", [])
        if not isinstance(raw_kws, list):
            raise ValueError(f"Category '{cat_name}' keywords must be a list.")

        cleaned_kws: List[str] = []
        for kw in raw_kws:
            if not isinstance(kw, str) or not kw.strip():
                raise ValueError(f"Empty or non-string keyword found in category '{cat_name}'.")
            norm = kw.strip()
            low = norm.lower()
            if low in seen_global:
                raise ValueError(f"Duplicate keyword '{norm}' found in category '{cat_name}'.")
            seen_global.add(low)
            cleaned_kws.append(norm)

        defaults = SUPPORTED_CUSTOM_CATEGORIES[cat_name]
        cleaned_cats[cat_name] = {
            "enabled": enabled,
            "priority": str(cat_body.get("priority") or defaults["priority"]).upper(),
            "mapped_category_code": str(cat_body.get("mapped_category_code") or defaults["mapped_category_code"]).upper(),
            "keywords": cleaned_kws,
        }

    raw_settings = data.get("settings") or {}
    if not isinstance(raw_settings, dict):
        raise ValueError("Custom keywords 'settings' must be a mapping.")
    merged_settings = {**DEFAULT_SETTINGS, **raw_settings}
    return {"categories": cleaned_cats, "settings": merged_settings}


def load_custom_keywords_config() -> Dict[str, Any]:
    path = _yaml_path()
    if not path.exists():
        return validate_custom_keywords_config(
            {
                "categories": {
                    k: {
                        "enabled": True,
                        "priority": v["priority"],
                        "mapped_category_code": v["mapped_category_code"],
                        "keywords": [],
                    }
                    for k, v in SUPPORTED_CUSTOM_CATEGORIES.items()
                },
                "settings": dict(DEFAULT_SETTINGS),
            }
        )
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML syntax in {path.name}: {exc}") from exc
    return validate_custom_keywords_config(loaded)


def save_custom_keywords_config(db: Session, cfg: Dict[str, Any], actor: Optional[User], notes: str) -> int:
    validated = validate_custom_keywords_config(cfg)
    path = _yaml_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(validated, allow_unicode=True, sort_keys=False), encoding="utf-8")

    latest = db.query(DetectionConfigVersion).order_by(DetectionConfigVersion.version_number.desc()).first()
    next_ver = (latest.version_number + 1) if latest else 1
    db.add(
        DetectionConfigVersion(
            version_number=next_ver,
            summary=notes[:255],
            created_by_id=actor.id if actor else None,
        )
    )
    record_audit_event(
        db,
        action="CUSTOM_KEYWORDS_UPDATED",
        resource_type="DETECTION_KEYWORDS",
        resource_id=str(next_ver),
        actor=actor,
        details={"notes": notes[:200], "version": next_ver},
    )
    db.commit()
    return next_ver


def keyword_entry_id(category: str, keyword: str) -> str:
    digest = hashlib.sha1(f"{category}:{keyword.strip().lower()}".encode("utf-8")).hexdigest()[:12]
    return f"kw-{digest}"


def list_custom_keywords_payload(db: Session) -> Dict[str, Any]:
    cfg = load_custom_keywords_config()
    items: List[Dict[str, Any]] = []
    for cat_name, cat_data in cfg["categories"].items():
        for kw in cat_data["keywords"]:
            items.append(
                {
                    "id": keyword_entry_id(cat_name, kw),
                    "category": cat_name,
                    "mapped_category_code": cat_data["mapped_category_code"],
                    "priority": cat_data["priority"],
                    "enabled": cat_data["enabled"],
                    "keyword": kw,
                }
            )
    versions = (
        db.query(DetectionConfigVersion)
        .order_by(DetectionConfigVersion.version_number.desc())
        .limit(15)
        .all()
    )
    return {
        "categories": cfg["categories"],
        "settings": cfg["settings"],
        "items": items,
        "versions": [
            {
                "version_number": v.version_number,
                "notes": v.summary,
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in versions
        ],
    }


def add_custom_keyword(db: Session, category: str, keyword: str, actor: Optional[User]) -> Dict[str, Any]:
    if category not in SUPPORTED_CUSTOM_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Unsupported category '{category}'.")
    clean_kw = (keyword or "").strip()
    if not clean_kw:
        raise HTTPException(status_code=400, detail="Keyword cannot be empty.")
    cfg = load_custom_keywords_config()
    cfg["categories"][category]["keywords"].append(clean_kw)
    try:
        ver = save_custom_keywords_config(db, cfg, actor, notes=f"Added keyword '{clean_kw}' to {category}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": keyword_entry_id(category, clean_kw),
        "category": category,
        "keyword": clean_kw,
        "version": ver,
    }


def update_custom_keyword(
    db: Session,
    entry_id: str,
    actor: Optional[User],
    new_keyword: Optional[str] = None,
    new_category: Optional[str] = None,
    category_enabled: Optional[bool] = None,
) -> Dict[str, Any]:
    cfg = load_custom_keywords_config()
    found_cat: Optional[str] = None
    found_idx: Optional[int] = None
    found_kw: Optional[str] = None

    for cat_name, cat_data in cfg["categories"].items():
        for idx, kw in enumerate(cat_data["keywords"]):
            if keyword_entry_id(cat_name, kw) == entry_id:
                found_cat, found_idx, found_kw = cat_name, idx, kw
                break
        if found_cat is not None:
            break

    if found_cat is None or found_idx is None or found_kw is None:
        raise HTTPException(status_code=404, detail="Keyword entry not found.")

    target_cat = new_category or found_cat
    if target_cat not in SUPPORTED_CUSTOM_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Unsupported category '{target_cat}'.")
    updated_kw = (new_keyword if new_keyword is not None else found_kw).strip()
    if not updated_kw:
        raise HTTPException(status_code=400, detail="Keyword cannot be empty.")

    cfg["categories"][found_cat]["keywords"].pop(found_idx)
    cfg["categories"][target_cat]["keywords"].append(updated_kw)
    if category_enabled is not None:
        cfg["categories"][target_cat]["enabled"] = bool(category_enabled)

    try:
        ver = save_custom_keywords_config(db, cfg, actor, notes=f"Updated keyword {entry_id} -> '{updated_kw}' ({target_cat})")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "id": keyword_entry_id(target_cat, updated_kw),
        "category": target_cat,
        "keyword": updated_kw,
        "enabled": cfg["categories"][target_cat]["enabled"],
        "version": ver,
    }


def delete_custom_keyword(db: Session, entry_id: str, actor: Optional[User]) -> Dict[str, Any]:
    cfg = load_custom_keywords_config()
    for cat_name, cat_data in cfg["categories"].items():
        for idx, kw in enumerate(cat_data["keywords"]):
            if keyword_entry_id(cat_name, kw) == entry_id:
                removed = cat_data["keywords"].pop(idx)
                ver = save_custom_keywords_config(db, cfg, actor, notes=f"Removed keyword '{removed}' from {cat_name}")
                return {"deleted": True, "id": entry_id, "keyword": removed, "version": ver}
    raise HTTPException(status_code=404, detail="Keyword entry not found.")


def _keyword_matches(text_norm: str, kw: str, settings: Dict[str, Any]) -> bool:
    needle = kw.strip().lower() if settings.get("case_insensitive", True) else kw.strip()
    if not needle:
        return False
    if needle.isascii() and " " not in needle:
        if settings.get("enable_spelling_variations", True) and len(needle) >= 4:
            # Match exact word or common inflection suffixes (e.g. escape -> escaping/escaped)
            return re.search(rf"\b{re.escape(needle)}(?:s|es|ed|ing)?\b", text_norm) is not None
        return re.search(rf"\b{re.escape(needle)}\b", text_norm) is not None
    return needle in text_norm


def match_custom_keywords(text: str) -> List[Dict[str, Any]]:
    """Return matched custom YAML keywords with category, priority, and mapped category code."""
    if not text or not text.strip():
        return []
    try:
        cfg = load_custom_keywords_config()
    except ValueError:
        return []
    settings = cfg.get("settings", DEFAULT_SETTINGS)
    text_norm = text.lower() if settings.get("case_insensitive", True) else text

    hits: List[Dict[str, Any]] = []
    for cat_name, cat_data in cfg["categories"].items():
        if not cat_data.get("enabled", True):
            continue
        for kw in cat_data.get("keywords", []):
            if _keyword_matches(text_norm, kw, settings):
                hits.append(
                    {
                        "id": keyword_entry_id(cat_name, kw),
                        "custom_category": cat_name,
                        "category_code": cat_data["mapped_category_code"],
                        "priority": cat_data["priority"],
                        "keyword": kw,
                        "source": "custom_yaml_keyword",
                    }
                )
    return hits
