"""Phase 28 automated tests: Backup & Disaster Recovery Centre, encryption, verification, and isolated restore."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase28_prison360.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ["BACKUP_ENCRYPTION_KEY"] = "test-phase28-strong-backup-key-32bytes"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import BackupArtifact, Prison, Role, User  # noqa: E402
from app.services.backup_dr import _backup_root, approve_and_execute_restore  # noqa: E402


@pytest.fixture(scope="module")
def client():
    get_settings.cache_clear()
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def p28_ctx(client):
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
        r_off = get_or_mk_role("OFFICER", ["evidence:view"])
        p_a = Prison(code="KA-BLR-P28", name="Bengaluru Central P28", location="Bengaluru")
        db.add(p_a)
        db.flush()

        def mk_user(email: str, name: str, role: Role, pid: str | None):
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("StrongPass@2026"),
                role_id=role.id,
                prison_id=pid,
                is_active=True,
            )
            db.add(u)
            db.flush()
            return u, {"Authorization": f"Bearer {create_access_token(u.id, role.code)}"}

        a1, h_a1 = mk_user("admin1.p28@prison360.gov.in", "Admin One", r_admin, None)
        a2, h_a2 = mk_user("admin2.p28@prison360.gov.in", "Admin Two", r_admin, None)
        off, h_off = mk_user("off.p28@prison360.gov.in", "Officer P28", r_off, p_a.id)
        db.commit()

        # Upload sample evidence so backup includes evidence file
        up = client.post(
            "/api/v1/evidence/upload",
            headers=h_a1,
            data={"title": "P28 Evidence File", "evidence_type": "DOCUMENT"},
            files={"file": ("p28_sample.txt", b"Backup verification sample evidence", "text/plain")},
        )
        assert up.status_code in (200, 201)

        return {"a1": (a1.id, h_a1), "a2": (a2.id, h_a2), "off": (off.id, h_off)}
    finally:
        db.close()


def test_rbac_blocks_non_admin_backup_access(client, p28_ctx):
    _, h_off = p28_ctx["off"]
    assert client.get("/api/v1/admin/backups", headers=h_off).status_code == 403
    assert client.post("/api/v1/admin/backups", headers=h_off, json={"backup_type": "FULL"}).status_code == 403
    assert client.get("/api/v1/admin/recovery/status", headers=h_off).status_code == 403


def test_encrypted_backup_verify_manifest_and_isolated_restore(client, p28_ctx, tmp_path):
    _, h_a1 = p28_ctx["a1"]
    a2_id, h_a2 = p28_ctx["a2"]

    # Create encrypted & verified backup
    res = client.post(
        "/api/v1/admin/backups",
        headers=h_a1,
        json={"backup_type": "FULL", "verify_after_create": True},
    )
    assert res.status_code == 201, res.text
    job = res.json()
    assert job["status"] == "VERIFIED"
    art = job["artifact"]
    assert art["is_encrypted"] is True
    assert art["encryption_algorithm"] == "AES-256-GCM"
    assert art["verification_status"] == "VERIFIED"

    # Manifest excludes secrets and contains inventory
    man = client.get(f"/api/v1/admin/backups/{job['id']}/manifest", headers=h_a1)
    assert man.status_code == 200
    man_json = man.json()
    assert man_json["completion_status"] == "COMPLETED"
    assert any("config/config_template.json" == f["path"] for f in man_json["file_inventory"])
    assert "secret_key" not in json_dump_lower(man_json)

    # Request isolated restore
    rst = client.post(
        "/api/v1/admin/restores",
        headers=h_a1,
        json={
            "backup_artifact_id": art["id"],
            "restore_target": "ISOLATED_SANDBOX",
            "recovery_reason": "Phase 28 isolated DR validation test",
        },
    )
    assert rst.status_code == 201, rst.text
    rst_id = rst.json()["id"]

    # Self-approval MUST fail with 403
    self_app = client.post(
        f"/api/v1/admin/restores/{rst_id}/approve",
        headers=h_a1,
        json={"remarks": "Self-approve attempt"},
    )
    assert self_app.status_code == 403

    # Independent Admin 2 executes isolated restore into tmp_path
    db = SessionLocal()
    try:
        completed = approve_and_execute_restore(
            db,
            restore_id=rst_id,
            approver=db.query(User).filter(User.id == a2_id).first(),
            remarks="Verified isolated restore",
            isolated_target_dir=tmp_path / "isolated_restore",
        )
        assert completed.status == "COMPLETED"
        assert completed.recovery_result["db_integrity"] == "ok"
        assert (tmp_path / "isolated_restore" / "database" / "prison360.db").exists()
        assert (tmp_path / "isolated_restore" / "manifest.json").exists()
    finally:
        db.close()


def test_corrupted_backup_detection_and_restore_rejection(client, p28_ctx):
    _, h_a1 = p28_ctx["a1"]

    res = client.post(
        "/api/v1/admin/backups",
        headers=h_a1,
        json={"backup_type": "FULL", "verify_after_create": True},
    )
    assert res.status_code == 201
    job = res.json()
    art = job["artifact"]

    # Corrupt the stored archive on disk
    archive_path = _backup_root() / Path(art["storage_reference"]).name
    data = bytearray(archive_path.read_bytes())
    data[-1] ^= 0xFF
    archive_path.write_bytes(bytes(data))

    ver = client.post(f"/api/v1/admin/backups/{job['id']}/verify", headers=h_a1)
    assert ver.status_code == 200
    assert ver.json()["verification_result"] == "FAILED"

    # Restore from corrupted backup MUST be rejected (409)
    rst = client.post(
        "/api/v1/admin/restores",
        headers=h_a1,
        json={
            "backup_artifact_id": art["id"],
            "restore_target": "ISOLATED_SANDBOX",
            "recovery_reason": "Attempt restore of corrupted backup",
        },
    )
    assert rst.status_code == 409


def json_dump_lower(obj: object) -> str:
    import json
    return json.dumps(obj).lower()
