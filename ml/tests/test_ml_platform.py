"""Unit tests for PRISON360 ML platform using small isolated temporary fixtures only."""

from __future__ import annotations

import struct
import wave
from pathlib import Path

import pytest

from prison360_ml.checkpoints.registry import ModelLifecycleStatus, ModelRegistry, RegistryEntry
from prison360_ml.datasets.schemas import (
    ASRAnnotation,
    ContextualAnnotation,
    ContextualLabel,
    DatasetManifest,
    DatasetTask,
    LanguageCode,
)
from prison360_ml.datasets.splitting import create_grouped_splits
from prison360_ml.datasets.validation import validate_manifest
from prison360_ml.evaluation.metrics import compute_cer, compute_wer, evaluate_classification
from prison360_ml.models.contextual_baseline import TfidfContextualBaseline
from prison360_ml.preprocessing.audio import convert_to_mono_16k_wav, inspect_audio_file


def _write_wav(path: Path, sr: int = 8000, ch: int = 1, dur_sec: float = 0.25) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        n = int(sr * dur_sec * ch)
        wf.writeframes(struct.pack(f"<{n}h", *([100] * n)))


def test_annotation_schema_validation():
    with pytest.raises(Exception):
        ASRAnnotation(
            record_id="r1",
            audio_path="a.wav",
            transcript="hello",
            language=LanguageCode.EN,
            start_time_sec=5.0,
            end_time_sec=2.0,  # invalid
        )
    ok = ContextualAnnotation(
        record_id="c1",
        text="Test sample",
        label=ContextualLabel.ROUTINE_CONVERSATION,
        language=LanguageCode.EN,
        annotator="annotator-1",
    )
    assert ok.label == ContextualLabel.ROUTINE_CONVERSATION


def test_manifest_validation_duplicates_and_missing(tmp_path: Path):
    wav = tmp_path / "sample.wav"
    _write_wav(wav)

    manifest = DatasetManifest(
        dataset_id="ds-test",
        dataset_name="Temporary Fixture",
        source="pytest_temp_fixture",
        license="test_only",
        consent_or_auth_ref="TEST-001",
        task=DatasetTask.CONTEXTUAL_CLASSIFICATION,
        records=[
            {"record_id": "1", "text": "hello world", "label": "ROUTINE_CONVERSATION", "language": "en", "audio_path": str(wav)},
            {"record_id": "2", "text": "hello world", "label": "ROUTINE_CONVERSATION", "language": "en", "audio_path": str(tmp_path / "missing.wav")},
        ],
    )
    report = validate_manifest(manifest)
    assert report["is_valid"] is False
    assert report["error_count"] == 1
    assert report["warning_count"] == 1


def test_leakage_free_grouped_split_and_no_silent_overwrite(tmp_path: Path):
    rows = [
        {"record_id": f"r{i}", "anonymous_speaker_id": f"SPK-{i // 2}", "text": f"text {i}", "label": "ROUTINE_CONVERSATION"}
        for i in range(10)
    ]
    out = tmp_path / "split.json"
    res = create_grouped_splits(rows, out, seed=42)
    assert sum(res["counts"].values()) == 10

    # Verify zero speaker overlap across splits
    spk_train = {r["anonymous_speaker_id"] for r in res["splits"]["train"]}
    spk_val = {r["anonymous_speaker_id"] for r in res["splits"]["val"]}
    spk_test = {r["anonymous_speaker_id"] for r in res["splits"]["test"]}
    assert spk_train.isdisjoint(spk_val)
    assert spk_train.isdisjoint(spk_test)
    assert spk_val.isdisjoint(spk_test)

    # Refuse silent overwrite
    with pytest.raises(FileExistsError):
        create_grouped_splits(rows, out, seed=99)


def test_audio_preprocessing_non_destructive(tmp_path: Path):
    src = tmp_path / "orig.wav"
    dst = tmp_path / "proc" / "mono16k.wav"
    _write_wav(src, sr=8000, ch=2, dur_sec=0.25)

    meta = inspect_audio_file(src)
    assert meta["ok"] is True
    assert meta["channels"] == 2

    with pytest.raises(ValueError):
        convert_to_mono_16k_wav(src, src)

    out = convert_to_mono_16k_wav(src, dst, target_sr=16000)
    assert out["sample_rate"] == 16000
    assert out["channels"] == 1
    assert dst.is_file()


def test_baseline_training_checkpoint_eval_and_registry(tmp_path: Path):
    texts = [
        "ordinary family visit schedule tomorrow",
        "please bring reading glasses next week",
        "direct threat to hurt someone tonight",
        "warning to break legs tomorrow morning",
    ]
    labels = [
        "ROUTINE_CONVERSATION",
        "ROUTINE_CONVERSATION",
        "DIRECT_THREAT_EXPRESSION",
        "DIRECT_THREAT_EXPRESSION",
    ]
    model = TfidfContextualBaseline(ngram_range=(1, 1)).fit(texts, labels)
    ckpt = tmp_path / "ckpt"
    model.save(ckpt, metadata={"experiment_id": "exp-001"})

    loaded = TfidfContextualBaseline.load(ckpt)
    preds = loaded.predict(texts)
    metrics = evaluate_classification(labels, preds)
    assert metrics["sample_count"] == 4
    assert 0.0 <= compute_wer("hello world", "hello there") <= 1.0
    assert 0.0 <= compute_cer("abc", "axc") <= 1.0

    reg = ModelRegistry(root=tmp_path / "registry")
    reg.register(
        RegistryEntry(
            model_id="m-001",
            model_name="tfidf_baseline",
            version="0.1.0",
            task="contextual_classification",
            architecture="tfidf_logreg",
            dataset_version="temp-1",
            experiment_id="exp-001",
            checkpoint_path=str(ckpt),
            evaluation_metrics=metrics,
        )
    )
    # Must NOT allow deployment before explicit approval
    with pytest.raises(ValueError):
        reg.update_status("m-001", ModelLifecycleStatus.DEPLOYED)
    reg.update_status("m-001", ModelLifecycleStatus.APPROVED, actor="research-admin")
    deployed = reg.update_status("m-001", ModelLifecycleStatus.DEPLOYED)
    assert deployed.status == ModelLifecycleStatus.DEPLOYED

