"""Verification tests for contextual alerting thresholds and language ID."""

from app.core.database import Base, SessionLocal, engine
from app.db_seed import seed_database
from app.services.contextual_classifier import get_contextual_classifier
from app.services.language_id import identify_segment_language


def _get_seeded_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database(db)
    db.commit()
    return db


def test_single_keyword_does_not_alert_and_escape_plan_does():
    db = _get_seeded_db()
    try:
        clf = get_contextual_classifier()

        # 1. Normal family calls (EN + KN) — must NOT alert
        normal_en = clf.classify_segment("Hello mom, I am fine, please call me tomorrow.", "en", db)
        assert normal_en.should_alert is False

        normal_kn = clf.classify_segment("ನಮಸ್ಕಾರ ಅಮ್ಮ, ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ, ನಾಳೆ ಮಾತನಾಡೋಣ.", "kn", db)
        assert normal_kn.should_alert is False

        # 2. Innocent sentences containing "jail" (EN) / "ಜೈಲು" (KN) — highlight only, NO alert
        innocent_en = clf.classify_segment("My uncle works near the old jail building.", "en", db)
        assert innocent_en.should_alert is False
        assert "jail" in innocent_en.matched_signals
        assert "highlight only" in innocent_en.explanation.lower()

        innocent_kn = clf.classify_segment("ಹಳೆಯ ಜೈಲು ರಸ್ತೆಯಲ್ಲಿ ನಮ್ಮ ಮನೆ ಇದೆ.", "kn", db)
        assert innocent_kn.should_alert is False
        assert "ಜೈಲು" in innocent_kn.matched_signals

        # 3. Genuine escape plans (EN + KN) — must alert as ESCAPE with "Why flagged:"
        escape_en = clf.classify_segment(
            "Tonight we will break out through the prison gate and jump the wall.",
            "en",
            db,
        )
        assert escape_en.should_alert is True
        assert escape_en.category_code == "ESCAPE"
        assert escape_en.explanation.startswith("Why flagged:")

        escape_kn = clf.classify_segment(
            "ನಾಳೆ ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ಜೈಲಿನ ಬಾಗಿಲು ದಾಟಿಕೊಂಡು ತಪ್ಪಿಸಿಕೊಳ್ಳು.",
            "kn",
            db,
        )
        assert escape_kn.should_alert is True
        assert escape_kn.category_code == "ESCAPE"
        assert escape_kn.explanation.startswith("Why flagged:")

        # 4. Threat split across two segments (EN + KN) via neighbor_context
        split_en = clf.classify_segment(
            "we will jump the wall",
            "en",
            db,
            neighbor_context="Tonight near the prison gate",
        )
        assert split_en.should_alert is True
        assert split_en.category_code == "ESCAPE"

        split_kn = clf.classify_segment(
            "ನಾಳೆ ಗೋಡೆ ಹಾರಿ ಹೋಗೋಣ",
            "kn",
            db,
            neighbor_context="ಜೈಲಿನ ಬಾಗಿಲು ಹತ್ತಿರ",
        )
        assert split_kn.should_alert is True
        assert split_kn.category_code == "ESCAPE"

        # 5. Innocent speech with a single UNUSUAL_TALK_MARKERS word must NOT alert
        innocent_whisper = clf.classify_segment("That movie had a quiet whisper scene.", "en", db)
        assert innocent_whisper.should_alert is False

        # 6. Reported speech & hypothetical talk stay separate from DIRECT_INDICATOR
        reported = clf.classify_segment("He said he will kill the witness.", "en", db)
        assert reported.context_classification == "REPORTED_SPEECH"
        assert reported.should_alert is False

        hypothetical = clf.classify_segment("In the movie they break out of jail.", "en", db)
        assert hypothetical.context_classification == "HYPOTHETICAL"
        assert hypothetical.should_alert is False
    finally:
        db.close()


def test_kannada_and_hindi_language_id():
    kn = identify_segment_language("ಇದು ಕನ್ನಡ ಭಾಷೆಯ ಸಂಭಾಷಣೆ")
    hi = identify_segment_language("यह हिंदी भाषा की बातचीत है")
    assert kn.code == "kn"
    assert hi.code == "hi"


def test_asr_uses_transcribe_task_and_native_script_prompts(tmp_path):
    from types import SimpleNamespace
    from app.services.asr_adapter import FasterWhisperAdapter

    captured = {}

    class DummyModel:
        def transcribe(self, path, **kwargs):
            captured.update(kwargs)
            seg = SimpleNamespace(
                start=0.0,
                end=2.0,
                text="ನಮಸ್ಕಾರ, ನಾಳೆ ಬನ್ನಿ",
                no_speech_prob=0.05,
                avg_logprob=-0.2,
                compression_ratio=1.1,
            )
            return iter([seg]), SimpleNamespace(language="kn")

    adapter = FasterWhisperAdapter(model_size="small")
    adapter._available = True
    adapter._model = DummyModel()
    adapter._prepare_16k_mono_wav = lambda p: p
    import wave

    dummy_audio = tmp_path / "sample.wav"
    with wave.open(str(dummy_audio), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 3200)

    res = adapter.transcribe_file(dummy_audio, language="kn")
    assert res.status == "COMPLETED"
    assert captured["task"] == "transcribe"
    assert captured["language"] == "kn"
    assert "ಕನ್ನಡ" in captured["initial_prompt"]
    assert res.segments[0].text == "ನಮಸ್ಕಾರ, ನಾಳೆ ಬನ್ನಿ"
    assert res.segments[0].speaker_label == "Speaker Unknown"


def test_accuracy_eval_does_not_persist_alerts():
    from app.models.entities import Alert, Incident
    from app.services.accuracy_eval import evaluate_labelled_testset

    db = _get_seeded_db()
    try:
        alerts_before = db.query(Alert).count()
        incidents_before = db.query(Incident).count()

        report = evaluate_labelled_testset(db)
        assert report["label"] == "Small test set, not real-world accuracy"
        assert report["total_items"] >= 12
        assert (
            report["correct_alerts"]
            + report["false_alarms"]
            + report["misses"]
            + report["correct_non_alerts"]
        ) == report["total_items"]
        assert db.query(Alert).count() == alerts_before
        assert db.query(Incident).count() == incidents_before
    finally:
        db.close()


def test_incident_pdf_html_and_rendering():
    from app.services.pdf_report import build_incident_report_html, render_html_to_pdf

    html_doc = build_incident_report_html(
        incident_id="inc-1",
        reference_code="INC-20261229-TEST1",
        recording_ref="REC-20261229-TEST1",
        created_at_iso="2026-12-29T12:00:00+00:00",
        category_name="Possible Escape-Related Discussion",
        category_code="ESCAPE",
        priority="CRITICAL",
        why_flagged="Why flagged: Possible Escape-Related Discussion — matched break out, prison gate.",
        start_time_sec=0.0,
        end_time_sec=8.5,
        segments=[
            {
                "start_time_sec": 0.0,
                "end_time_sec": 4.0,
                "speaker_label": "Officer Real Name",
                "language_label": "Kannada",
                "text": "ನಾಳೆ ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ತಪ್ಪಿಸಿಕೊಳ್ಳು.",
            },
            {
                "start_time_sec": 4.0,
                "end_time_sec": 8.5,
                "speaker_label": "Speaker 2",
                "language_label": "Hindi",
                "text": "दीवार फांदकर भाग जाना है।",
            },
        ],
        excerpt="ನಾಳೆ ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ತಪ್ಪಿಸಿಕೊಳ್ಳು.",
        translation="Escape over the wall tomorrow night.",
        officer_decision="Not yet reviewed",
        officer_name="Not yet reviewed",
        officer_remarks="Not yet reviewed",
    )
    assert "INC-20261229-TEST1" in html_doc
    assert "REC-20261229-TEST1" in html_doc
    assert "AI suggestion; verified status is the officer's decision shown above." in html_doc
    assert "Not yet reviewed" in html_doc
    assert "Speaker 1" in html_doc
    assert "Speaker 2" in html_doc
    assert "Officer Real Name" not in html_doc
    assert "ನಾಳೆ ರಾತ್ರಿ ಗೋಡೆ ಹಾರಿ ತಪ್ಪಿಸಿಕೊಳ್ಳು." in html_doc
    assert "दीवार फांदकर भाग जाना है।" in html_doc

    pdf_bytes = render_html_to_pdf(html_doc)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000


def test_asr_low_confidence_routes_to_mixed(tmp_path):
    from types import SimpleNamespace
    from app.services.asr_adapter import FasterWhisperAdapter

    class DummyLowConfModel:
        def transcribe(self, path, **kwargs):
            seg = SimpleNamespace(
                start=0.0,
                end=2.0,
                text="naale baruttini ok",
                no_speech_prob=0.05,
                avg_logprob=-0.2,
                compression_ratio=1.1,
            )
            return iter([seg]), SimpleNamespace(language="ur", language_probability=0.35)

    adapter = FasterWhisperAdapter(model_size="small", lid_confidence_floor=0.55)
    adapter._available = True
    adapter._model = DummyLowConfModel()
    adapter._prepare_16k_mono_wav = lambda p: p
    import wave

    dummy_audio = tmp_path / "sample.wav"
    with wave.open(str(dummy_audio), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 3200)

    res = adapter.transcribe_file(dummy_audio, language="mixed")
    assert res.status == "COMPLETED"
    assert res.segments[0].detected_language == "mixed"
