"""Configurable storage path resolution (zero hardcoded personal machine paths)."""

from __future__ import annotations

import os
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[3]


def get_data_root() -> Path:
    env = os.environ.get("PRISON360_ML_DATA_ROOT")
    root = Path(env).expanduser().resolve() if env else (ML_ROOT / "data").resolve()
    return root


def get_model_root() -> Path:
    env = os.environ.get("PRISON360_ML_MODEL_ROOT")
    root = Path(env).expanduser().resolve() if env else (ML_ROOT / "checkpoints").resolve()
    return root


def get_experiments_root() -> Path:
    env = os.environ.get("PRISON360_ML_EXPERIMENTS_ROOT")
    root = Path(env).expanduser().resolve() if env else (ML_ROOT / "experiments").resolve()
    return root


def get_reports_root() -> Path:
    env = os.environ.get("PRISON360_ML_REPORTS_ROOT")
    root = Path(env).expanduser().resolve() if env else (ML_ROOT / "reports").resolve()
    return root


def ensure_workspace_dirs() -> dict[str, Path]:
    data_root = get_data_root()
    dirs = {
        "raw": data_root / "raw",
        "processed": data_root / "processed",
        "annotations": data_root / "annotations",
        "manifests": data_root / "manifests",
        "splits": data_root / "splits",
        "exports": data_root / "exports",
        "models": get_model_root(),
        "experiments": get_experiments_root(),
        "reports": get_reports_root(),
    }
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs

