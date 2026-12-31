"""Phase 27 automated tests: Two-Person Evidence Approval & Dual Authorization."""

from __future__ import annotations

import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase27_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    EvidenceApprovalRequest,
    EvidenceItem,
    EvidenceLedgerEvent,
    Prison,
    Role,
    User,
)


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="module")
def p27_ctx(client):
    db = SessionLocal()
    try:
        def get_or_mk_role(code: str, perms: list[str]) -> Role:
            existing = db.query(Role).filter(Role.code == code).first()
            if existing:
                return existing
            r = Role(code=code, name=code, permissions=perms)
            db.add(r)
            db.flush()
            return r

        r_admin = get_or_mk_role("ADMIN", ["*"])
        r_sup = get_or_mk_role("SUPERVISOR", ["evidence:view", "alerts:manage", "incidents:manage"])
        r_off = get_or_mk_role("OFFICER", ["evidence:view"])
        r_aud = get_or_mk_role("AUDITOR", ["evidence:view", "audit:view"])

        p_a = Prison(code="KA-BLR-P27", name="Bengaluru Central P27", location="Bengaluru, Karnataka")
        p_b = Prison(code="KA-MYS-P27", name="Mysuru Central P27", location="Mysuru, Karnataka")
        db.add_all([p_a, p_b])
        db.flush()

        def mk_user(email: str, name: str, role: Role, prison_id: str | None) -> tuple[User, dict[str, str]]:
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("StrongPass@2026"),
                role_id=role.id,
                prison_id=prison_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            tok = create_access_token(u.id, role.code)
            return u, {"Authorization": f"Bearer {tok}"}

        admin, h_admin = mk_user("admin.p27@prison360.gov.in", "Admin P27", r_admin, None)
        off_a, h_off_a = mk_user("off.a.p27@prison360.gov.in", "Officer A", r_off, p_a.id)
        sup_a, h_sup_a = mk_user("sup.a.p27@prison360.gov.in", "Supervisor A", r_sup, p_a.id)
        sup_b, h_sup_b = mk_user("sup.b.p27@prison360.gov.in", "Supervisor B", r_sup, p_b.id)
        aud_a, h_aud_a = mk_user("aud.a.p27@prison360.gov.in", "Auditor A", r_aud, p_a.id)
        db.commit()

        # Upload a legal-hold evidence item in Prison A
        up = client.post(
            "/api/v1/evidence/upload",
            headers=h_off_a,
            data={"title": "Restricted Call Intercept", "evidence_type": "DOCUMENT", "legal_hold": "true"},
            files={"file": ("restricted_note.txt", b"Sensitive confidential evidence content", "text/plain")},
        )
        assert up.status_code in (200, 201), up.text
        ev_id = up.json()["id"]

        return {
            "prison_a": p_a.id,
            "prison_b": p_b.id,
            "ev_id": ev_id,
            "admin": (admin.id, h_admin),
            "off_a": (off_a.id, h_off_a),
            "sup_a": (sup_a.id, h_sup_a),
            "sup_b": (sup_b.id, h_sup_b),
            "aud_a": (aud_a.id, h_aud_a),
        }
    finally:
        db.close()


def test_policies_and_admin_update(client, p27_ctx):
    _, h_off_a = p27_ctx["off_a"]
    _, h_admin = p27_ctx["admin"]

    res = client.get("/api/v1/admin/evidence/approval-policies", headers=h_off_a)
    assert res.status_code == 200
    action_types = {p["action_type"] for p in res.json()}
    assert {"RESTRICTED_EXPORT", "CUSTODY_TRANSFER", "EXCEPTIONAL_ACCESS", "RETENTION_EXCEPTION"} <= action_types

    # Non-admin cannot update policy
    deny = client.patch(
        "/api/v1/admin/evidence/approval-policies/RESTRICTED_EXPORT",
        headers=h_off_a,
        json={"default_expiry_hours": 12},
    )
    assert deny.status_code == 403

    ok = client.patch(
        "/api/v1/admin/evidence/approval-policies/RESTRICTED_EXPORT",
        headers=h_admin,
        json={"default_expiry_hours": 12},
    )
    assert ok.status_code == 200
    assert ok.json()["default_expiry_hours"] == 12


def test_controlled_export_requires_approval_before_download(client, p27_ctx):
    _, h_off_a = p27_ctx["off_a"]
    ev_id = p27_ctx["ev_id"]

    req = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={"evidence_id": ev_id, "action_type": "RESTRICTED_EXPORT", "reason": "Verify pre-approval export block"},
    ).json()
    blocked = client.get(f"/api/v1/evidence/approval-requests/{req['id']}/export", headers=h_off_a)
    assert blocked.status_code == 403


def test_full_dual_auth_export_and_separation_of_duties(client, p27_ctx):
    _, h_off_a = p27_ctx["off_a"]
    _, h_sup_a = p27_ctx["sup_a"]
    _, h_sup_b = p27_ctx["sup_b"]
    _, h_aud_a = p27_ctx["aud_a"]
    ev_id = p27_ctx["ev_id"]

    # Auditor cannot create approval requests
    aud_res = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_aud_a,
        json={"evidence_id": ev_id, "action_type": "RESTRICTED_EXPORT", "reason": "Auditor check"},
    )
    assert aud_res.status_code == 403

    # Officer A creates RESTRICTED_EXPORT request
    create = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={"evidence_id": ev_id, "action_type": "RESTRICTED_EXPORT", "reason": "Court production copy needed."},
    )
    assert create.status_code == 201, create.text
    req = create.json()
    req_id = req["id"]
    assert req["status"] == "PENDING"
    assert len(req["payload_hash"]) == 64

    # Self-approval MUST fail with 403
    self_app = client.post(
        f"/api/v1/evidence/approval-requests/{req_id}/approve",
        headers=h_off_a,
        json={"remarks": "Trying to self-approve"},
    )
    assert self_app.status_code == 403
    assert "Self-approval" in self_app.json()["detail"]

    # Cross-prison Supervisor B MUST fail with 403
    cross = client.post(
        f"/api/v1/evidence/approval-requests/{req_id}/approve",
        headers=h_sup_b,
        json={"remarks": "Cross prison"},
    )
    assert cross.status_code == 403

    # Export before approval MUST fail
    pre_dl = client.get(f"/api/v1/evidence/approval-requests/{req_id}/export", headers=h_off_a)
    assert pre_dl.status_code == 403

    # Independent Supervisor A approves & executes
    app_res = client.post(
        f"/api/v1/evidence/approval-requests/{req_id}/approve",
        headers=h_sup_a,
        json={"remarks": "Verified court order and chain of custody."},
    )
    assert app_res.status_code == 200, app_res.text
    approved = app_res.json()
    assert approved["status"] == "EXECUTED"
    assert approved["export_package"] is not None

    # Controlled export download succeeds and contains evidence + manifest.json
    dl = client.get(f"/api/v1/evidence/approval-requests/{req_id}/export", headers=h_off_a)
    assert dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
        names = set(zf.namelist())
        assert "restricted_note.txt" in names
        assert "manifest.json" in names
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["approval_request_id"] == req_id
        assert manifest["payload_hash"] == req["payload_hash"]

    # Ledger recorded EVIDENCE_EXPORTED
    db = SessionLocal()
    try:
        ev_led = (
            db.query(EvidenceLedgerEvent)
            .filter(EvidenceLedgerEvent.evidence_id == ev_id, EvidenceLedgerEvent.event_type == "EVIDENCE_EXPORTED")
            .first()
        )
        assert ev_led is not None
    finally:
        db.close()


def test_reject_cancel_expiry_and_retention_exception(client, p27_ctx):
    _, h_off_a = p27_ctx["off_a"]
    _, h_sup_a = p27_ctx["sup_a"]
    _, h_admin = p27_ctx["admin"]
    ev_id = p27_ctx["ev_id"]

    # 1. Reject flow
    r1 = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={"evidence_id": ev_id, "action_type": "EXCEPTIONAL_ACCESS", "reason": "Need urgent review"},
    ).json()
    rej = client.post(
        f"/api/v1/evidence/approval-requests/{r1['id']}/reject",
        headers=h_admin,
        json={"remarks": "Insufficient case reference."},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    # Re-approving a rejected request returns 409
    again = client.post(
        f"/api/v1/evidence/approval-requests/{r1['id']}/approve",
        headers=h_admin,
        json={"remarks": "Retry"},
    )
    assert again.status_code == 409

    # 2. Cancel flow
    r2 = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={"evidence_id": ev_id, "action_type": "EXCEPTIONAL_ACCESS", "reason": "Duplicate request"},
    ).json()
    can = client.post(
        f"/api/v1/evidence/approval-requests/{r2['id']}/cancel",
        headers=h_off_a,
        json={"remarks": "No longer needed"},
    )
    assert can.status_code == 200
    assert can.json()["status"] == "CANCELLED"

    # 3. Expiry enforcement
    r3 = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={"evidence_id": ev_id, "action_type": "EXCEPTIONAL_ACCESS", "reason": "Will expire"},
    ).json()
    db = SessionLocal()
    try:
        row = db.query(EvidenceApprovalRequest).filter(EvidenceApprovalRequest.id == r3["id"]).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    exp = client.post(
        f"/api/v1/evidence/approval-requests/{r3['id']}/approve",
        headers=h_admin,
        json={"remarks": "Late approval"},
    )
    assert exp.status_code == 409

    # 4. Retention exception
    r4 = client.post(
        "/api/v1/evidence/approval-requests",
        headers=h_off_a,
        json={
            "evidence_id": ev_id,
            "action_type": "RETENTION_EXCEPTION",
            "reason": "Extend retention for appellate proceedings",
            "request_payload": {"retention_days": 1095, "legal_hold": True},
        },
    ).json()
    app4 = client.post(
        f"/api/v1/evidence/approval-requests/{r4['id']}/approve",
        headers=h_admin,
        json={"remarks": "Approved extended retention."},
    )
    assert app4.status_code == 200
    assert app4.json()["status"] == "EXECUTED"

    db = SessionLocal()
    try:
        ev = db.query(EvidenceItem).filter(EvidenceItem.id == ev_id).first()
        assert ev.retention_days == 1095
        assert ev.legal_hold is True
    finally:
        db.close()
