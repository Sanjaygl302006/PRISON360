"""Tests for Prison Management, Prisoner Records, Approved Contacts, Isolation, and RBAC."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_prisoners.db"
os.environ["ASR_PROVIDER"] = "unavailable"
os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    engine.dispose()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_prison_isolation_contacts_and_audit(client: TestClient):
    # 1. Initialize Super/Admin
    setup = client.post(
        "/api/v1/auth/setup",
        json={"email": "global@example.org", "full_name": "Global Admin", "password": "StrongPassword!1", "role_code": "ADMIN"},
    )
    assert setup.status_code == 201
    admin_hdr = _auth(setup.json()["access_token"])

    # 2. Create two prisons
    p1 = client.post("/api/v1/prisons", headers=admin_hdr, json={"code": "KP-A", "name": "Prison Alpha", "location": "City A"})
    p2 = client.post("/api/v1/prisons", headers=admin_hdr, json={"code": "KP-B", "name": "Prison Beta", "location": "City B"})
    assert p1.status_code == 201 and p2.status_code == 201
    prison_a = p1.json()["id"]
    prison_b = p2.json()["id"]

    # 3. Create Prison Admin scoped to Prison A, Records Officer scoped to Prison A, and Auditor
    client.post("/api/v1/admin/users", headers=admin_hdr, json={
        "email": "padmin-a@example.org", "full_name": "Prison Admin A", "password": "StrongPassword!1",
        "role_code": "PRISON_ADMIN", "prison_id": prison_a,
    })
    client.post("/api/v1/admin/users", headers=admin_hdr, json={
        "email": "records-a@example.org", "full_name": "Records A", "password": "StrongPassword!1",
        "role_code": "RECORDS_OFFICER", "prison_id": prison_a,
    })
    client.post("/api/v1/admin/users", headers=admin_hdr, json={
        "email": "auditor@example.org", "full_name": "Auditor", "password": "StrongPassword!1",
        "role_code": "AUDITOR",
    })

    pa_hdr = _auth(_login(client, "padmin-a@example.org", "StrongPassword!1"))
    rec_hdr = _auth(_login(client, "records-a@example.org", "StrongPassword!1"))
    aud_hdr = _auth(_login(client, "auditor@example.org", "StrongPassword!1"))

    # 4. Register prisoner in Prison A (by Records Officer) and Prison B (by Global Admin)
    pr_a = client.post("/api/v1/prisoners", headers=rec_hdr, json={
        "official_ref": "REF-A-001", "full_name": "Record Alpha", "prison_id": prison_a, "block_ward": "Block 1",
    })
    pr_b = client.post("/api/v1/prisoners", headers=admin_hdr, json={
        "official_ref": "REF-B-001", "full_name": "Record Beta", "prison_id": prison_b, "block_ward": "Block 2",
    })
    assert pr_a.status_code == 201 and pr_b.status_code == 201
    id_a = pr_a.json()["id"]
    id_b = pr_b.json()["id"]

    # 5. Prison-level isolation: Prison Admin A CANNOT list or view or edit Prison B prisoner
    listed_a = client.get("/api/v1/prisoners", headers=pa_hdr).json()
    assert [x["id"] for x in listed_a] == [id_a]
    assert client.get(f"/api/v1/prisoners/{id_b}", headers=pa_hdr).status_code == 403
    assert client.patch(f"/api/v1/prisoners/{id_b}", headers=pa_hdr, json={"block_ward": "Hacked"}).status_code == 403

    # 6. Auditor is strictly read-only
    assert client.post("/api/v1/prisoners", headers=aud_hdr, json={
        "official_ref": "DENY", "full_name": "Denied", "prison_id": prison_a,
    }).status_code == 403
    assert client.patch(f"/api/v1/prisoners/{id_a}", headers=aud_hdr, json={"block_ward": "Nope"}).status_code == 403

    # 7. Calling permission update logs previous -> new values
    upd = client.patch(f"/api/v1/prisoners/{id_a}", headers=pa_hdr, json={
        "calling_allowed": False, "calling_restriction_reason": "Pending inquiry",
    })
    assert upd.status_code == 200
    assert upd.json()["calling_allowed"] is False

    # 8. Add & approve normal contact, add privileged legal contact
    cnt_ok = client.post(f"/api/v1/prisoners/{id_a}/contacts", headers=rec_hdr, json={
        "contact_name": "Family Contact", "relationship_type": "Sibling", "verified_reference": "VER-100",
    })
    assert cnt_ok.status_code == 201
    approved = client.patch(f"/api/v1/contacts/{cnt_ok.json()['id']}", headers=pa_hdr, json={
        "approval_status": "APPROVED", "calling_permission_status": "ALLOWED",
    })
    assert approved.status_code == 200
    assert approved.json()["authorising_officer_name"] == "Prison Admin A"

    cnt_legal = client.post(f"/api/v1/prisoners/{id_a}/contacts", headers=rec_hdr, json={
        "contact_name": "Legal Counsel", "relationship_type": "Lawyer", "is_legal_privileged": True,
    })
    assert cnt_legal.status_code == 201

    # 9. Privileged legal communication MUST be blocked from monitoring (403)
    blocked_live = client.post("/api/v1/live/sessions", headers=pa_hdr, json={
        "prison_id": prison_a, "prisoner_id": id_a, "contact_id": cnt_legal.json()["id"], "consent_confirmed": True,
    })
    assert blocked_live.status_code == 403

    # 10. Check administrative history records diffs
    prof = client.get(f"/api/v1/prisoners/{id_a}", headers=pa_hdr).json()
    event_types = {h["event_type"] for h in prof["history"]}
    assert "PRISONER_REGISTERED" in event_types
    assert "CALLING_PERMISSION_CHANGED" in event_types
    assert "CONTACT_APPROVED" in event_types
    call_evt = next(h for h in prof["history"] if h["event_type"] == "CALLING_PERMISSION_CHANGED")
    assert call_evt["previous_values"]["calling_allowed"] is True
    assert call_evt["new_values"]["calling_allowed"] is False

