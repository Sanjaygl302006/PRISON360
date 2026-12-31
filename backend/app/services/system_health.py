"""Phase 31: Real-time System Health Monitoring & Deduplicated Health Alerts (no secret leakage)."""

from __future__ import annotations

import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import BackupJob, LiveSession, Recording
from app.services.asr_adapter import get_asr_adapter
from app.services.live_hub import alert_hub


def collect_system_health_metrics(db: Session) -> Dict[str, Any]:
    settings = get_settings()

    # 1. Database connectivity & query latency
    db_ok = True
    db_latency_ms = 0.0
    try:
        t0 = time.perf_counter()
        db.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        db_ok = False

    # 2. Storage utilization (evidence vault directory)
    storage_path = Path(settings.local_storage_path)
    storage_path.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(str(storage_path))
    disk_used_pct = round((disk.used / disk.total) * 100.0, 1) if disk.total > 0 else 0.0

    # 3. Audio processing queue & failures
    pending_recs = (
        db.query(func.count(Recording.id))
        .filter(Recording.processing_status.in_(["UPLOADED", "TRANSCRIPTION_PENDING", "PROCESSING"]))
        .scalar()
        or 0
    )
    failed_recs = (
        db.query(func.count(Recording.id))
        .filter(Recording.processing_status == "FAILED")
        .scalar()
        or 0
    )
    active_live = (
        db.query(func.count(LiveSession.id))
        .filter(LiveSession.status == "ACTIVE")
        .scalar()
        or 0
    )
    failed_backups = (
        db.query(func.count(BackupJob.id))
        .filter(BackupJob.status == "FAILED")
        .scalar()
        or 0
    )

    # 4. ASR & Compute resources (graceful fallback if psutil/torch absent)
    asr = get_asr_adapter().status_info()
    cpu_pct = None
    ram_pct = None
    try:
        import psutil  # type: ignore

        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
        ram_pct = round(float(psutil.virtual_memory().percent), 1)
    except Exception:
        pass

    gpu_available = False
    gpu_name = None
    try:
        import torch  # type: ignore

        gpu_available = bool(torch.cuda.is_available())
        if gpu_available:
            gpu_name = str(torch.cuda.get_device_name(0))
    except Exception:
        gpu_available = False

    ws_alert_clients = len(alert_hub._subscribers) if hasattr(alert_hub, "_subscribers") else 0
    ws_live_clients = 0

    # 5. Deduplicated health alerts
    health_alerts: List[Dict[str, str]] = []
    if not db_ok:
        health_alerts.append({"code": "DB_DISCONNECTED", "severity": "CRITICAL", "message": "Database connectivity check failed."})
    if disk_used_pct >= 90.0:
        health_alerts.append({"code": "STORAGE_HIGH", "severity": "HIGH", "message": f"Evidence storage disk usage at {disk_used_pct}%."})
    if not asr.get("available"):
        health_alerts.append({"code": "ASR_UNAVAILABLE", "severity": "MEDIUM", "message": "Local Whisper ASR model is not loaded/available."})
    if failed_recs > 0:
        health_alerts.append({"code": "PROCESSING_FAILURES", "severity": "MEDIUM", "message": f"{failed_recs} recording(s) in FAILED processing state."})
    if failed_backups > 0:
        health_alerts.append({"code": "BACKUP_FAILURES", "severity": "HIGH", "message": f"{failed_backups} backup job(s) failed."})

    overall = "HEALTHY"
    if not db_ok:
        overall = "CRITICAL"
    elif any(a["severity"] in ("HIGH", "CRITICAL") for a in health_alerts):
        overall = "DEGRADED"
    elif health_alerts:
        overall = "ATTENTION"

    return {
        "overall_status": overall,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "database": {"connected": db_ok, "latency_ms": db_latency_ms},
        "storage": {
            "total_gb": round(disk.total / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "used_percent": disk_used_pct,
        },
        "queues": {
            "pending_recordings": pending_recs,
            "failed_recordings": failed_recs,
            "active_live_sessions": active_live,
            "failed_backups": failed_backups,
        },
        "ai_service": {
            "asr_provider": asr.get("provider"),
            "asr_available": bool(asr.get("available")),
            "whisper_model": settings.whisper_asr_model or settings.whisper_model_size,
            "gpu_available": gpu_available,
            "gpu_name": gpu_name,
            "cpu_percent": cpu_pct,
            "ram_percent": ram_pct,
        },
        "websockets": {
            "alert_subscribers": ws_alert_clients,
            "live_subscribers": ws_live_clients,
        },
        "health_alerts": health_alerts,
    }
