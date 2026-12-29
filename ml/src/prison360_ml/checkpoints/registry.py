"""Versioned local Model Registry enforcing explicit approval before deployment."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from prison360_ml.utils.paths import get_model_root


class ModelLifecycleStatus(str, Enum):
    EXPERIMENTAL = "EXPERIMENTAL"
    EVALUATED = "EVALUATED"
    APPROVED = "APPROVED"
    DEPLOYED = "DEPLOYED"
    ARCHIVED = "ARCHIVED"


class RegistryEntry(BaseModel):
    model_id: str
    model_name: str
    version: str
    task: str
    architecture: str
    dataset_version: str
    experiment_id: str
    checkpoint_path: str
    evaluation_metrics: Dict[str, Any] = Field(default_factory=dict)
    status: ModelLifecycleStatus = ModelLifecycleStatus.EXPERIMENTAL
    approved_by: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ModelRegistry:
    """JSON-backed append/update registry stored under PRISON360_ML_MODEL_ROOT."""

    def __init__(self, root: Optional[Path] = None):
        self.root = (root or get_model_root()).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "registry.json"

    def _read(self) -> List[RegistryEntry]:
        if not self.index_path.is_file():
            return []
        raw = json.loads(self.index_path.read_text(encoding="utf-8"))
        return [RegistryEntry.model_validate(item) for item in raw]

    def _write(self, entries: List[RegistryEntry]) -> None:
        self.index_path.write_text(
            json.dumps([e.model_dump(mode="json") for e in entries], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def register(self, entry: RegistryEntry) -> RegistryEntry:
        entries = self._read()
        if any(e.model_id == entry.model_id for e in entries):
            raise ValueError(f"Model ID '{entry.model_id}' already registered.")
        entries.append(entry)
        self._write(entries)
        return entry

    def list_models(self, task: Optional[str] = None) -> List[RegistryEntry]:
        entries = self._read()
        if task:
            entries = [e for e in entries if e.task == task]
        return entries

    def update_status(self, model_id: str, new_status: ModelLifecycleStatus, actor: Optional[str] = None) -> RegistryEntry:
        entries = self._read()
        for e in entries:
            if e.model_id == model_id:
                if new_status == ModelLifecycleStatus.DEPLOYED and e.status != ModelLifecycleStatus.APPROVED:
                    raise ValueError("Models must be explicitly APPROVED before deployment.")
                e.status = new_status
                if new_status == ModelLifecycleStatus.APPROVED:
                    e.approved_by = actor
                self._write(entries)
                return e
        raise KeyError(f"Model ID '{model_id}' not found.")

