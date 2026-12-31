"""Phase 29 automated tests: Multi-Prison State Command Centre & prison-level isolation."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_phase29_state_command.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Prison, Role, User  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def p29_data(client):
    db = SessionLocal()
    try:
        p1 = Prison(code="P29-BLR", name="Central Prison Bengaluru", location="Parappana Agrahara", district="Bengaluru Urban", state="Karnataka")
        p2 = Prison(code="P29-MYS", name="Central Prison Mysuru", location="Mysuru", district="Mysuru", state="Karnataka")
        db.add_all([p1, p2])
        db.flush()

        adm_role = db.query(Role).filter(Role.code == "ADMIN").first()
        pa_role = db.query(Role).filter(Role.code == "PRISON_ADMIN").first()
        off_role = db.query(Role).filter(Role.code == "OFFICER").first()

        state_adm = User(
            email="p29_state_admin@prison360.gov.in",
            full_name="State Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=adm_role.id,
            prison_id=None,
            is_active=True,
        )
        p1_adm = User(
            email="p29_blr_admin@prison360.gov.in",
            full_name="BLR Prison Admin",
            password_hash=hash_password("StrongPass@2026"),
            role_id=pa_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        p1_off = User(
            email="p29_blr_off@prison360.gov.in",
            full_name="BLR Officer",
            password_hash=hash_password("StrongPass@2026"),
            role_id=off_role.id,
            prison_id=p1.id,
            is_active=True,
        )
        db.add_all([state_adm, p1_adm, p1_off])
        db.commit()
        return {
            "p1_id": p1.id,
            "p2_id": p2.id,
            "state_adm": state_adm.email,
            "p1_adm": p1_adm.email,
            "p1_off": p1_off.email,
        }
    finally:
        db.close()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@2026"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_state_command_scope_isolation_and_config(client, p29_data):
    state_tok = _login(client, p29_data["state_adm"])
    p1_adm_tok = _login(client, p29_data["p1_adm"])
    p1_off_tok = _login(client, p29_data["p1_off"])

    # State admin sees both prisons
    r_state = client.get("/api/v1/state-command/dashboard", headers={"Authorization": f"Bearer {state_tok}"})
    assert r_state.status_code == 200, r_state.text
    body = r_state.json()
    assert body["scope"] == "STATE_WIDE"
    codes = {f["code"] for f in body["facilities"]}
    assert {"P29-BLR", "P29-MYS"}.issubset(codes)

    # Prison admin sees ONLY their own prison (never P29-MYS)
    r_p1 = client.get("/api/v1/state-command/dashboard", headers={"Authorization": f"Bearer {p1_adm_tok}"})
    assert r_p1.status_code == 200
    p1_codes = {f["code"] for f in r_p1.json()["facilities"]}
    assert p1_codes == {"P29-BLR"}

    # Cross-prison detail & config blocked (403)
    r_cross = client.get(f"/api/v1/state-command/prisons/{p29_data['p2_id']}", headers={"Authorization": f"Bearer {p1_adm_tok}"})
    assert r_cross.status_code == 403

    r_cross_cfg = client.patch(
        f"/api/v1/state-command/prisons/{p29_data['p2_id']}/config",
        headers={"Authorization": f"Bearer {p1_adm_tok}"},
        json={"operational_status": "MAINTENANCE"},
    )
    assert r_cross_cfg.status_code == 403

    # Officer cannot update prison config (403)
    r_off_cfg = client.patch(
        f"/api/v1/state-command/prisons/{p29_data['p1_id']}/config",
        headers={"Authorization": f"Bearer {p1_off_tok}"},
        json={"operational_status": "MAINTENANCE"},
    )
    assert r_off_cfg.status_code == 403

    # State admin updates P29-MYS config + analytics endpoint works
    r_upd = client.patch(
        f"/api/v1/state-command/prisons/{p29_data['p2_id']}/config",
        headers={"Authorization": f"Bearer {state_tok}"},
        json={"district": "Mysuru", "operational_status": "MAINTENANCE"},
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["operational_status"] == "MAINTENANCE"

    r_ana = client.get("/api/v1/state-command/analytics", headers={"Authorization": f"Bearer {state_tok}"})
    assert r_ana.status_code == 200
    assert "comparison" in r_ana.json()
