"""Video metadata extraction, credential redaction, frame sampling, and visual safety-event analysis."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2

from app.core.storage import get_storage_backend
from app.services.ai_provider_vault import _decrypt_key, _encrypt_key

VISUAL_EVENT_CATEGORIES = {
    "PHYSICAL_ALTERCATION",
    "PERSON_FALLING",
    "UNUSUAL_CROWDING",
    "RESTRICTED_AREA_ENTRY",
    "LOITERING",
    "SMOKE_FIRE",
    "OBJECT_LEFT_BEHIND",
    "GENERAL_SAFETY",
}


def encrypt_stream_uri(raw_uri: str) -> str:
    clean = (raw_uri or "").strip()
    return _encrypt_key(clean) if clean else ""


def redact_stream_uri(encrypted_or_raw: str) -> str:
    """Return scheme + host/path with any embedded username/password redacted."""
    raw = (encrypted_or_raw or "").strip()
    if not raw:
        return ""
    try:
        raw = _decrypt_key(raw)
    except Exception:
        pass
    return re.sub(r"://([^:@/]+):([^@/]+)@", "://***:***@", raw)


def inspect_video_metadata(video_path: Path) -> Dict[str, Any]:
    """Extract duration, resolution, FPS, and audio-stream presence using PyAV / OpenCV."""
    width = 0
    height = 0
    fps = 0.0
    duration_sec = 0.0
    has_audio = False

    try:
        import av

        with av.open(str(video_path)) as container:
            v_stream = next((s for s in container.streams if s.type == "video"), None)
            a_stream = next((s for s in container.streams if s.type == "audio"), None)
            has_audio = a_stream is not None
            if v_stream is not None:
                width = int(v_stream.width or 0)
                height = int(v_stream.height or 0)
                if v_stream.average_rate:
                    fps = round(float(v_stream.average_rate), 2)
            if container.duration:
                duration_sec = round(float(container.duration) / av.time_base, 2)
    except Exception:
        pass

    if width == 0 or fps == 0.0:
        cap = cv2.VideoCapture(str(video_path))
        try:
            if cap.isOpened():
                width = width or int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = height or int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                fps = fps or round(float(cap.get(cv2.CAP_PROP_FPS) or 0.0), 2)
                frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
                if duration_sec <= 0.0 and fps > 0.0 and frames > 0.0:
                    duration_sec = round(frames / fps, 2)
        finally:
            cap.release()

    return {
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}" if width and height else "",
        "fps": fps,
        "duration_sec": duration_sec,
        "has_audio": has_audio,
    }


def analyze_video_frames(
    video_path: Path,
    sample_interval_sec: float = 1.0,
    max_samples: int = 30,
    recording_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Sample frames with OpenCV and detect candidate visual safety events (always requiring human review)."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []

    events: List[Dict[str, Any]] = []
    storage = get_storage_backend()
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 10.0
        step_frames = max(1, int(fps * sample_interval_sec))
        prev_gray = None
        frame_idx = 0
        sampled = 0

        while sampled < max_samples:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                break

            t_sec = round(frame_idx / fps, 2)
            small = cv2.resize(frame, (320, 180))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            # 1. Rapid motion / possible altercation indicator
            if prev_gray is not None:
                diff = cv2.absdiff(prev_gray, gray)
                motion_ratio = float((diff > 35).sum()) / float(gray.size)
                if motion_ratio >= 0.28 and len(events) < 5:
                    ok_enc, buf = cv2.imencode(".jpg", small)
                    frame_key = None
                    if ok_enc:
                        frame_key, _, _ = storage.save_bytes(
                            buf.tobytes(),
                            f"{uuid.uuid4().hex[:8]}.jpg",
                            prefix=f"video_frames/{recording_id or 'ad_hoc'}",
                        )
                    events.append(
                        {
                            "event_category": "PHYSICAL_ALTERCATION",
                            "severity": "HIGH",
                            "start_time_sec": max(0.0, round(t_sec - sample_interval_sec, 2)),
                            "end_time_sec": t_sec,
                            "model_name": "opencv-motion-safety-v1",
                            "model_version": "1.0.0",
                            "confidence": round(min(0.92, 0.45 + motion_ratio), 2),
                            "evidence_frame_key": frame_key,
                            "explanation": (
                                f"Rapid high-area frame motion ({round(motion_ratio * 100, 1)}% pixels changed) "
                                f"at {t_sec}s; flagged for officer visual verification."
                            ),
                        }
                    )

            # 2. Bright orange/red flame-like saturation spike (smoke/fire indicator)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            fire_mask = (hsv[:, :, 0] <= 22) & (hsv[:, :, 1] >= 160) & (hsv[:, :, 2] >= 180)
            fire_ratio = float(fire_mask.sum()) / float(gray.size)
            if fire_ratio >= 0.15 and not any(e["event_category"] == "SMOKE_FIRE" for e in events):
                ok_enc, buf = cv2.imencode(".jpg", small)
                frame_key = None
                if ok_enc:
                    frame_key, _, _ = storage.save_bytes(
                        buf.tobytes(),
                        f"{uuid.uuid4().hex[:8]}.jpg",
                        prefix=f"video_frames/{recording_id or 'ad_hoc'}",
                    )
                events.append(
                    {
                        "event_category": "SMOKE_FIRE",
                        "severity": "CRITICAL",
                        "start_time_sec": t_sec,
                        "end_time_sec": round(t_sec + sample_interval_sec, 2),
                        "model_name": "opencv-motion-safety-v1",
                        "model_version": "1.0.0",
                        "confidence": round(min(0.90, 0.50 + fire_ratio), 2),
                        "evidence_frame_key": frame_key,
                        "explanation": (
                            f"High-intensity flame/smoke spectral region ({round(fire_ratio * 100, 1)}%) "
                            f"detected at {t_sec}s; requires immediate human verification."
                        ),
                    }
                )

            prev_gray = gray
            frame_idx += step_frames
            sampled += 1
    finally:
        cap.release()

    return events


def correlate_audio_video_events(
    audio_detections: List[Any],
    visual_events: List[Any],
    window_sec: float = 5.0,
) -> List[Dict[str, Any]]:
    """Correlate independent audio detections and visual events by media timestamp overlap.

    Never assigns speech to a visible person or infers identity/causation.
    """
    correlations: List[Dict[str, Any]] = []
    for det in audio_detections:
        if getattr(det, "category_code", "ROUTINE") == "ROUTINE":
            continue
        a_start = float(getattr(det, "start_time_sec", 0.0) or 0.0)
        a_end = float(getattr(det, "end_time_sec", a_start) or a_start)
        for vev in visual_events:
            v_start = float(getattr(vev, "start_time_sec", 0.0) or 0.0)
            v_end = float(getattr(vev, "end_time_sec", v_start) or v_start)
            # Check interval overlap within +/- window_sec
            overlaps = (a_start <= v_end + window_sec) and (v_start <= a_end + window_sec)
            if not overlaps:
                continue
            delta = round(abs(a_start - v_start), 2)
            correlations.append(
                {
                    "audio_detection_id": det.id,
                    "visual_event_id": vev.id,
                    "camera_id": getattr(vev, "camera_id", None),
                    "audio_timestamp_sec": a_start,
                    "video_timestamp_sec": v_start,
                    "window_sec": float(window_sec),
                    "audio_category": getattr(det, "category_code", ""),
                    "visual_category": getattr(vev, "event_category", ""),
                    "audio_confidence": getattr(det, "confidence", None),
                    "visual_confidence": getattr(vev, "confidence", None),
                    "correlation_explanation": (
                        f"Temporal overlap (delta={delta}s <= {window_sec}s): "
                        f"audio '{getattr(det, 'category_code', '')}' at {a_start}s and "
                        f"visual '{getattr(vev, 'event_category', '')}' at {v_start}s. "
                        "Correlation does not establish causation or speaker identity; human review required."
                    ),
                }
            )
    return correlations

