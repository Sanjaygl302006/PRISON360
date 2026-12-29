"""Phase 4 automated tests: DB integrity, FKs, unique constraints, rollback, migrations, and cross-prison isolation."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError

from app.core.database import Base, SessionLocal, engine, get_db
from app.core.security import create_access_token, hash_password
from app.db_seed import seed_database
from app.main import app
from app.models.entities import (
    Alert,
    Detection,
    EvidenceNote,
    Incident,
    Prison,
    Prisoner,
    Recording,
    Role,
    User,
)


def _setup_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database(db)
    db.commit()
    return db


def test_all_19_tables_and_session_cleanup():
    db = _setup_db()
    try:
        tables = set(inspect(engine).get_table_names())
        expected = {
            "roles", "prisons", "users", "prisoners", "approved_contacts",
            "prisoner_history_events", "audio_sources", "recordings", "live_sessions",
            "transcript_segments", "detection_categories", "detection_config_versions",
            "detection_rules", "detections", "alerts", "incidents",
            "evidence_notes", "audit_logs", "system_settings",
        }
        assert expected.issubset(tables)

        gen = get_db()
        sess = next(gen)
        assert sess.is_active
        with pytest.raises(StopIteration):
            next(gen)
    finally:
        db.close()


def test_foreign_key_unique_and_rollback_constraints():
    db = _setup_db()
    try:
        # Invalid FK (non-existent prison_id) must fail with IntegrityError
        bad_prisoner = Prisoner(
            prisoner_code="PRN-BAD-FK",
            official_ref="REF-BAD-FK",
            full_name="Invalid FK Test",
            prison_id="non-existent-prison-id",
        )
        db.add(bad_prisoner)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Unique constraint on prison code
        p = db.query(Prison).filter(Prison.code == "DB-P1").first()
        if not p:
            p = Prison(code="DB-P1", name="DB Test Prison 1", location="Zone 1")
            db.add(p)
            db.commit()
        dup = Prison(code="DB-P1", name="Duplicate Prison", location="Zone 2")
        db.add(dup)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_cross_prison_alert_incident_evidence_and_csv_isolation():
    db = _setup_db()
    try:
        p1 = db.query(Prison).filter(Prison.code == "ISO-P1").first()
        if not p1:
            p1 = Prison(code="ISO-P1", name="Isolation Prison 1", location="A")
            db.add(p1)
        p2 = db.query(Prison).filter(Prison.code == "ISO-P2").first()
        if not p2:
            p2 = Prison(code="ISO-P2", name="Isolation Prison 2", location="B")
            db.add(p2)
        db.commit()
        db.refresh(p1)
        db.refresh(p2)

        role_sup = db.query(Role).filter(Role.code == "SUPERVISOR").first()
        u2 = db.query(User).filter(User.email == "sup_p2@prison360.org").first()
        if not u2:
            u2 = User(
                email="sup_p2@prison360.org",
                full_name="Supervisor P2",
                facility="Isolation Prison 2",
                prison_id=p2.id,
                password_hash=hash_password("StrongPass123!"),
                role_id=role_sup.id,
                is_active=True,
            )
            db.add(u2)
            db.commit()
            db.refresh(u2)

        rec1 = Recording(
            reference_code="REC-ISO-DB1",
            title="P1 Audio",
            original_filename="p1.wav",
            prison_id=p1.id,
        )
        db.add(rec1)
        db.flush()
        det1 = Detection(
            recording_id=rec1.id,
            category_code="ESCAPE",
            category_name="Possible Escape-Related Discussion",
            priority="CRITICAL",
            transcript_excerpt="break out tonight",
        )
        db.add(det1)
        db.flush()
        alt1 = Alert(
            alert_code="ALT-ISO-DB1",
            detection_id=det1.id,
            recording_id=rec1.id,
            category_code="ESCAPE",
            category_name="Possible Escape-Related Discussion",
            priority="CRITICAL",
            summary="Escape indicator",
            excerpt="break out tonight",
        )
        db.add(alt1)
        db.flush()
        inc1 = Incident(
            reference_code="INC-ISO-DB1",
            alert_id=alt1.id,
            detection_id=det1.id,
            recording_id=rec1.id,
            category_code="ESCAPE",
            category_name="Possible Escape-Related Discussion",
            priority="CRITICAL",
            title="P1 Escape Incident",
            transcript_excerpt="break out tonight",
        )
        db.add(inc1)
        db.commit()

        tok_p2 = create_access_token(u2.id, "SUPERVISOR")
        with TestClient(app) as client:
            h = {"Authorization": f"Bearer {tok_p2}"}
            assert client.patch(f"/api/v1/alerts/{alt1.id}", headers=h, json={"status": "ACKNOWLEDGED"}).status_code == 403
            assert client.get(f"/api/v1/incidents/{inc1.id}", headers=h).status_code == 403
            assert client.patch(f"/api/v1/incidents/{inc1.id}", headers=h, json={"status": "ESCALATED"}).status_code == 403
            assert client.get(f"/api/v1/incidents/{inc1.id}/report.pdf", headers=h).status_code == 403
            assert client.post(f"/api/v1/recordings/{rec1.id}/evidence-notes", headers=h, json={"note": "Cross prison note"}).status_code == 403

            csv_res = client.get("/api/v1/reports/export.csv", headers=h)
            assert csv_res.status_code == 200
            assert "INC-ISO-DB1" not in csv_res.text
    finally:
        db.close()


def test_alembic_upgrade_on_temp_db(tmp_path: Path):
    temp_db = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{temp_db.as_posix()}")

    # Run upgrade via direct engine URL override
    eng = create_engine(f"sqlite:///{temp_db.as_posix()}")
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    eng.dispose()

    eng2 = create_engine(f"sqlite:///{temp_db.as_posix()}")
    tables = set(inspect(eng2).get_table_names())
    eng2.dispose()
    assert "alembic_version" in tables
    assert "recordings" in tables
    assert "incidents" in tables
