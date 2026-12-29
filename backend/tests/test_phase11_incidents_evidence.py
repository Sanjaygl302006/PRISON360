"""Phase 11 automated tests: incidents, evidence vault, SHA-256 verification, legal hold, and chain of custody."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase11_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, EvidenceItem, Incident, Prison, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _tok(u: User) -> str:
    return create_access_token(u.id, u.role.code)


@pytest.fixture(scope="module")
def p11_users(client):
    db = SessionLocal()
    try:
        p1 = db.query(Prison).filter(Prison.code == "P11-A").first() or Prison(code="P11-A", name="P11 Prison A", location="BLR")
        p2 = db.query(Prison).filter(Prison.code == "P11-B").first() or Prison(code="P11-B", name="P11 Prison B", location="MYS")
        db.add_all([p1, p2])
        db.flush()

        def _u(email: str, name: str, role_code: str, prison_id: str | None) -> User:
            ex = db.query(User).filter(User.email == email).first()
            if ex:
                return ex
            role = db.query(Role).filter(Role.code == role_code).first()
            assert role is not None
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("Phase11Pass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u

        off_a = _u("p11_off_a@prison360.local", "P11 Officer A", "OFFICER", p1.id)
        case_a = _u("p11_case_a@prison360.local", "P11 Case A", "CASE_OFFICER", p1.id)
        off_b = _u("p11_off_b@prison360.local", "P11 Officer B", "OFFICER", p2.id)
        aud_a = _u("p11_aud_a@prison360.local", "P11 Auditor A", "AUDITOR", p1.id)
        rec_a = _u("p11_rec_a@prison360.local", "P11 Records A", "RECORDS_OFFICER", p1.id)

        inc_a = Incident(
            reference_code="INC-P11-A1",
            category_code="ESCAPE",
            category_name="Possible Escape-Related Discussion",
            priority="CRITICAL",
            status="PENDING_REVIEW",
            title="P11 Incident A1",
            transcript_excerpt="Test excerpt",
        )
        db.add(inc_a)
        db.commit()
        return {
            "off_a": {"Authorization": f"Bearer {_tok(off_a)}"},
            "case_a": {"Authorization": f"Bearer {_tok(case_a)}"},
            "off_b": {"Authorization": f"Bearer {_tok(off_b)}"},
            "aud_a": {"Authorization": f"Bearer {_tok(aud_a)}"},
            "rec_a": {"Authorization": f"Bearer {_tok(rec_a)}"},
            "case_a_id": case_a.id,
            "off_b_id": off_b.id,
            "inc_a_id": inc_a.id,
        }
    finally:
        db.close()


def test_incident_assignment_and_cross_prison_guard(client, p11_users):
    inc_id = p11_users["inc_a_id"]

    # Valid assignment within same prison
    ok = client.patch(
        f"/api/v1/incidents/{inc_id}",
        headers=p11_users["case_a"],
        json={"status": "UNDER_INVESTIGATION", "assigned_to_id": p11_users["case_a_id"], "officer_remarks": "Investigating"},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "UNDER_INVESTIGATION"
    assert ok.json()["assigned_to_id"] == p11_users["case_a_id"]

    # Assigning officer from Prison B is blocked (403)
    bad_assign = client.patch(
        f"/api/v1/incidents/{inc_id}",
        headers=p11_users["case_a"],
        json={"assigned_to_id": p11_users["off_b_id"]},
    )
    assert bad_assign.status_code == 403

    # Search filter works
    srch = client.get("/api/v1/incidents?search=INC-P11-A1", headers=p11_users["case_a"])
    assert srch.status_code == 200
    assert len(srch.json()) == 1


def test_evidence_upload_custody_legal_hold_and_tamper_detection(client, p11_users):
    headers_a = p11_users["case_a"]
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    # Reject unsupported extension / mismatched signature
    assert client.post(
        "/api/v1/evidence/upload",
        headers=headers_a,
        files={"file": ("bad.exe", b"MZ\x90\x00", "application/octet-stream")},
        data={"title": "Bad File"},
    ).status_code == 400
    assert client.post(
        "/api/v1/evidence/upload",
        headers=headers_a,
        files={"file": ("fake.pdf", b"NOT_A_PDF", "application/pdf")},
        data={"title": "Fake PDF"},
    ).status_code == 400

    # Auditor cannot upload (read-only)
    assert client.post(
        "/api/v1/evidence/upload",
        headers=p11_users["aud_a"],
        files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Auditor Upload"},
    ).status_code == 403

    # Successful upload linked to incident with legal_hold=True
    up = client.post(
        "/api/v1/evidence/upload",
        headers=headers_a,
        files={"file": ("court_order.pdf", pdf_bytes, "application/pdf")},
        data={
            "title": "Court Order PDF",
            "evidence_type": "DOCUMENT",
            "incident_id": p11_users["inc_a_id"],
            "legal_hold": "true",
        },
    )
    assert up.status_code == 201
    ev = up.json()
    ev_id = ev["id"]
    assert ev["sha256_checksum"] == expected_sha
    assert ev["legal_hold"] is True
    assert ev["status"] == "LEGAL_HOLD"
    assert len(ev["custody_events"]) == 1
    assert ev["custody_events"][0]["action"] == "UPLOADED_AND_STORED"

    # Cross-prison user & Records Officer cannot download or view
    assert client.get(f"/api/v1/evidence/{ev_id}/download", headers=p11_users["off_b"]).status_code == 403
    assert client.get(f"/api/v1/evidence/{ev_id}/download", headers=p11_users["rec_a"]).status_code == 403

    # Authorized download & verify append custody events
    dl = client.get(f"/api/v1/evidence/{ev_id}/download", headers=headers_a)
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    ver = client.get(f"/api/v1/evidence/{ev_id}/verify", headers=headers_a)
    assert ver.status_code == 200
    assert ver.json()["verified"] is True

    # Cannot dispose while under legal hold (409)
    disp_blocked = client.post(
        f"/api/v1/evidence/{ev_id}/custody",
        headers=headers_a,
        json={"action": "DISPOSED", "purpose": "Attempted disposal"},
    )
    assert disp_blocked.status_code == 409

    # Append-only custody timeline now has UPLOADED_AND_STORED, ACCESSED_VIEWED, CHECKSUM_VERIFIED
    detail = client.get(f"/api/v1/evidence/{ev_id}", headers=headers_a)
    assert detail.status_code == 200
    actions = [c["action"] for c in detail.json()["custody_events"]]
    assert actions == ["UPLOADED_AND_STORED", "ACCESSED_VIEWED", "CHECKSUM_VERIFIED"]

    # Tamper stored file and verify mismatch is detected
    db = SessionLocal()
    try:
        db_ev = db.query(EvidenceItem).filter(EvidenceItem.id == ev_id).first()
        assert db_ev is not None
        stored = Path(get_storage_backend().get_path(db_ev.storage_key))
        stored.write_bytes(pdf_bytes + b"TAMPERED")
    finally:
        db.close()

    ver_bad = client.get(f"/api/v1/evidence/{ev_id}/verify", headers=headers_a)
    assert ver_bad.status_code == 200
    assert ver_bad.json()["verified"] is False

    # Audit logs recorded
    db = SessionLocal()
    try:
        audit_actions = {a.action for a in db.query(AuditLog).all()}
        assert "EVIDENCE_UPLOADED" in audit_actions
        assert "EVIDENCE_DOWNLOADED" in audit_actions
        assert "EVIDENCE_VERIFIED" in audit_actions
        assert "INCIDENT_UPDATED" in audit_actions
    finally:
        db.close()
