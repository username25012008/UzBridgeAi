import os
from pathlib import Path
import tempfile

import pytest
from fastapi.testclient import TestClient

# Configure isolated test DB and PDF storage before importing app
_TMP_DIR = Path(tempfile.mkdtemp(prefix="uzbridge_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DIR / 'test.db'}"
os.environ["PDF_STORAGE_PATH"] = str(_TMP_DIR / "pdfs")
os.environ["APP_MODE"] = "demo"
os.environ["MAX_OPERATOR_SEATS"] = "1"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_1_login_roles_profiles_and_refresh(client: TestClient):
    # Invalid password rejected
    bad = client.post("/api/v1/auth/login", json={"username": "manager", "password": "WrongPassword!"})
    assert bad.status_code == 401

    mgr = login(client, "manager", "Manager123!")
    assert mgr["role"] == "REGIONAL_MANAGER"
    assert mgr["user"]["username"] == "manager"

    op = login(client, "operator", "Operator123!")
    assert op["role"] == "OPERATOR"
    assert op["user"]["profile"]["max_operator_seats"] == 1

    dir_auth = login(client, "director", "Director123!")
    assert dir_auth["role"] == "DIRECTOR"

    # Refresh token works
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": mgr["refresh_token"]})
    assert ref.status_code == 200
    assert ref.json()["role"] == "REGIONAL_MANAGER"

    # Profile GET & PATCH works without modifying role
    prof = client.get("/api/v1/profile", headers=auth_headers(mgr["access_token"]))
    assert prof.status_code == 200
    upd = client.patch(
        "/api/v1/profile",
        json={"region": "Toshkent shahri"},
        headers=auth_headers(mgr["access_token"]),
    )
    assert upd.status_code == 200
    assert upd.json()["role"] == "REGIONAL_MANAGER"

    # Logout works
    out = client.post("/api/v1/auth/logout", headers=auth_headers(mgr["access_token"]))
    assert out.status_code == 200


def test_2_role_security_rbac_enforcement(client: TestClient):
    mgr_tok = login(client, "manager", "Manager123!")["access_token"]
    op_tok = login(client, "operator", "Operator123!")["access_token"]
    dir_tok = login(client, "director", "Director123!")["access_token"]

    # Unauthenticated blocked
    assert client.get("/api/v1/complaints").status_code == 401
    assert client.get("/api/v1/director/approvals").status_code == 401

    # Operator & Manager cannot access Director endpoints
    assert client.get("/api/v1/director/approvals", headers=auth_headers(op_tok)).status_code == 403
    assert client.get("/api/v1/director/approvals", headers=auth_headers(mgr_tok)).status_code == 403
    assert client.get("/api/v1/director/dashboard", headers=auth_headers(mgr_tok)).status_code == 403
    assert client.post("/api/v1/director/approvals/fake-id/approve", headers=auth_headers(op_tok)).status_code == 403
    assert client.post("/api/v1/director/approvals/fake-id/approve", headers=auth_headers(mgr_tok)).status_code == 403

    # Operator & Director cannot submit manager approval requests
    complaints = client.get("/api/v1/complaints", headers=auth_headers(mgr_tok)).json()["items"]
    cid = complaints[0]["id"]
    assert (
        client.post(
            f"/api/v1/complaints/{cid}/approval-requests",
            json={"proposed_status": "Hal etildi", "manager_note": "Sinov qaydi"},
            headers=auth_headers(op_tok),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/complaints/{cid}/approval-requests",
            json={"proposed_status": "Hal etildi", "manager_note": "Sinov qaydi"},
            headers=auth_headers(dir_tok),
        ).status_code
        == 403
    )

    # Manager & Director cannot mutate operator status
    assert (
        client.patch(
            "/api/v1/operator/status",
            json={"status": "BREAK"},
            headers=auth_headers(mgr_tok),
        ).status_code
        == 403
    )


def test_3_4_5_6_approval_workflow_and_notifications(client: TestClient):
    mgr_tok = login(client, "manager", "Manager123!")["access_token"]
    dir_tok = login(client, "director", "Director123!")["access_token"]

    # Pick a complaint without an active pending request (M-2026-1001)
    complaints = client.get("/api/v1/complaints", headers=auth_headers(mgr_tok)).json()["items"]
    target = next(c for c in complaints if c["complaint_number"] == "M-2026-1001")
    original_status = target["status"]

    # TEST 3: Manager submits update -> PENDING_APPROVAL, official status unchanged
    sub_res = client.post(
        f"/api/v1/complaints/{target['id']}/approval-requests",
        json={
            "proposed_status": "Ko‘rib chiqilmoqda",
            "manager_note": "Provayderga rasmiy xat tayyorlandi, ko‘rib chiqishga o‘tkazish so‘raladi.",
        },
        headers=auth_headers(mgr_tok),
    )
    assert sub_res.status_code == 201, sub_res.text
    req_data = sub_res.json()
    assert req_data["approval_status"] == "PENDING_APPROVAL"
    assert req_data["current_status"] == original_status
    assert req_data["proposed_status"] == "Ko‘rib chiqilmoqda"

    # Official status MUST still be unchanged
    after_sub = client.get(f"/api/v1/complaints/{target['id']}", headers=auth_headers(mgr_tok)).json()
    assert after_sub["status"] == original_status

    # Duplicate pending submission on same complaint blocked
    dup_sub = client.post(
        f"/api/v1/complaints/{target['id']}/approval-requests",
        json={"proposed_status": "Hal etildi", "manager_note": "Ikkinchi so‘rov"},
        headers=auth_headers(mgr_tok),
    )
    assert dup_sub.status_code == 409

    # Director received notification
    dir_notifs = client.get("/api/v1/notifications", headers=auth_headers(dir_tok)).json()
    assert any(n["related_approval_id"] == req_data["id"] for n in dir_notifs["items"])

    # Director reviews 5-section approval detail
    detail_res = client.get(f"/api/v1/director/approvals/{req_data['id']}", headers=auth_headers(dir_tok))
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["citizen"]["full_name"]
    assert detail["complaint"]["complaint_number"] == "M-2026-1001"
    assert detail["manager_request"]["manager_note"]
    assert "pdf_url" in detail["documents"]
    assert len(detail["history"]["approval_history"]) >= 1

    # TEST 4: Director approves
    app_res = client.post(f"/api/v1/director/approvals/{req_data['id']}/approve", headers=auth_headers(dir_tok))
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["status"] == "APPROVED"
    assert app_res.json()["complaint_status"] == "Ko‘rib chiqilmoqda"

    # Official status is now updated & note saved
    after_app = client.get(f"/api/v1/complaints/{target['id']}", headers=auth_headers(mgr_tok)).json()
    assert after_app["status"] == "Ko‘rib chiqilmoqda"
    assert len(after_app["notes"]) >= 1

    # TEST 6: Duplicate approval rejected with 409
    dup_app = client.post(f"/api/v1/director/approvals/{req_data['id']}/approve", headers=auth_headers(dir_tok))
    assert dup_app.status_code == 409

    # TEST 5: Submit another update & Director rejects with reason
    sub2 = client.post(
        f"/api/v1/complaints/{target['id']}/approval-requests",
        json={"proposed_status": "Hal etildi", "manager_note": "Yakunlash taklifi"},
        headers=auth_headers(mgr_tok),
    ).json()

    # Rejection without valid reason fails validation
    bad_rej = client.post(
        f"/api/v1/director/approvals/{sub2['id']}/reject",
        json={"reason": "no"},
        headers=auth_headers(dir_tok),
    )
    assert bad_rej.status_code == 422

    rej = client.post(
        f"/api/v1/director/approvals/{sub2['id']}/reject",
        json={"reason": "Abonent bilan qayta ulanish tezligi o‘lchab tasdiqlanmagan."},
        headers=auth_headers(dir_tok),
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    # Official status preserved
    after_rej = client.get(f"/api/v1/complaints/{target['id']}", headers=auth_headers(mgr_tok)).json()
    assert after_rej["status"] == "Ko‘rib chiqilmoqda"

    # Manager notified with rejection reason
    mgr_notifs = client.get("/api/v1/notifications", headers=auth_headers(mgr_tok)).json()
    assert any(
        n["related_approval_id"] == sub2["id"] and "o‘lchab tasdiqlanmagan" in n["description"]
        for n in mgr_notifs["items"]
    )

    # Manager can resubmit corrected request after rejection
    resub = client.post(
        f"/api/v1/complaints/{target['id']}/approval-requests",
        json={"proposed_status": "Hal etildi", "manager_note": "Tezlik 95 Mbit/s ga tiklandi, fuqaro tasdiqladi."},
        headers=auth_headers(mgr_tok),
    )
    assert resub.status_code == 201


def test_7_python_pdf_generation_and_auth_view(client: TestClient):
    mgr_tok = login(client, "manager", "Manager123!")["access_token"]
    complaints = client.get("/api/v1/complaints", headers=auth_headers(mgr_tok)).json()["items"]
    cid = complaints[0]["id"]

    # Unauthenticated PDF access rejected
    assert client.get(f"/api/v1/complaints/{cid}/pdf").status_code == 401

    gen = client.post(f"/api/v1/complaints/{cid}/generate-pdf", headers=auth_headers(mgr_tok))
    assert gen.status_code == 200
    assert gen.json()["status"] == "READY"

    pdf_res = client.get(f"/api/v1/complaints/{cid}/pdf", headers=auth_headers(mgr_tok))
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")


def test_8_operator_handoff_queue_and_call_controls(client: TestClient):
    op_tok = login(client, "operator", "Operator123!")["access_token"]

    # Simulate first AI handoff while operator is ONLINE
    sim1 = client.post("/api/v1/ai/call/simulate-handoff", json={}, headers=auth_headers(op_tok))
    assert sim1.status_code == 201, sim1.text
    call1_id = sim1.json()["call_id"]
    assert sim1.json()["queued"] is False

    incoming = client.get("/api/v1/operator/incoming-calls", headers=auth_headers(op_tok)).json()
    assert any(x["call_id"] == call1_id and x["pdf_status"] == "READY" for x in incoming)

    # Operator accepts call -> status becomes ON_CALL
    acc = client.post(f"/api/v1/operator/calls/{call1_id}/accept", headers=auth_headers(op_tok))
    assert acc.status_code == 200
    assert acc.json()["status"] == "ON_CALL"

    # Simulate second AI handoff while operator is ON_CALL -> enters waiting queue
    sim2 = client.post(
        "/api/v1/ai/call/simulate-handoff",
        json={"phone": "+998908882233", "citizen_name": "Dilbar Saidova"},
        headers=auth_headers(op_tok),
    )
    assert sim2.status_code == 201
    assert sim2.json()["queued"] is True
    assert sim2.json()["waiting_count"] >= 1

    # Active call controls: mute, hold, resume, add note, end
    assert client.post(f"/api/v1/operator/calls/{call1_id}/mute", headers=auth_headers(op_tok)).json()["is_muted"] is True
    assert client.post(f"/api/v1/operator/calls/{call1_id}/hold", headers=auth_headers(op_tok)).json()["status"] == "ON_HOLD"
    assert client.post(f"/api/v1/operator/calls/{call1_id}/resume", headers=auth_headers(op_tok)).json()["status"] == "OPERATOR_ON_CALL"
    note_res = client.post(
        f"/api/v1/operator/calls/{call1_id}/notes",
        json={"content": "Fuqaro bilan bog‘lanildi, texnik guruh yuborildi."},
        headers=auth_headers(op_tok),
    )
    assert note_res.status_code == 201

    end_res = client.post(f"/api/v1/operator/calls/{call1_id}/end", headers=auth_headers(op_tok))
    assert end_res.status_code == 200
    assert end_res.json()["status"] == "COMPLETED"
    assert end_res.json()["next_call"] is not None
