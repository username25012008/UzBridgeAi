import os
from pathlib import Path
import tempfile

import pytest
from fastapi.testclient import TestClient

_TMP_DIR = Path(tempfile.mkdtemp(prefix="uzbridge_int_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DIR / 'test_int.db'}"
os.environ["PDF_STORAGE_PATH"] = str(_TMP_DIR / "pdfs")
os.environ["ATTACHMENTS_STORAGE_PATH"] = str(_TMP_DIR / "attachments")
os.environ["APP_MODE"] = "demo"
os.environ["MAX_OPERATOR_SEATS"] = "1"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_1_ai_intake_personal_data_encryption_and_draft(client: TestClient):
    mgr = auth_headers(client, "manager", "Manager123!")
    op = auth_headers(client, "operator", "Operator123!")

    # Simulate incoming citizen call with Uzbek transcript & passport number
    res = client.post(
        "/api/v1/ai/call/intake",
        json={
            "caller_phone": "+998909112233",
            "language": "uz",
            "transcript": (
                "AI: Assalomu alaykum! Siz UzBridge AI markaziga qo'ng'iroq qildingiz.\n"
                "Fuqaro: Mening ismim Farrux Alimov. Pasportim AB9876543. "
                "Manzilim Toshkent viloyati, Zangiota tumani. "
                "Mahallamizda elektr ta'minoti 3 kundan beri uzilgan, 350 000 so'm zarar ko'rdim."
            ),
            "gender": "Erkak",
            "birth_year": 1990,
            "employment_status": "Ishlaydi",
            "confirmed_by_citizen": True,
        },
        headers=op,
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["is_draft"] is False
    assert data["pdf_status"] == "READY"
    assert data["routing_status"] == "ROUTED"
    assert data["ai_validated"]["category_code"] == "CAT_JKH"
    assert data["ai_validated"]["subcategory_code"] == "JKH_ELECTRICITY"

    # Verify list response masks passport and never exposes plaintext
    detail = client.get(f"/api/v1/complaints/{data['complaint_id']}", headers=mgr).json()
    assert detail["citizen"]["passport_masked"] == "AB*****43"
    assert "AB9876543" not in str(detail)

    # TEST 10 SECURITY: Operator CANNOT read full passport; Manager CAN (and audit logged)
    cit_id = detail["citizen"]["id"]
    assert client.get(f"/api/v1/citizens/{cit_id}/passport", headers=op).status_code == 403
    pass_res = client.get(f"/api/v1/citizens/{cit_id}/passport", headers=mgr)
    assert pass_res.status_code == 200
    assert pass_res.json()["passport_number"] == "AB9876543"

    # Early hangup saves draft with missing_fields and does not fabricate personal info
    draft = client.post(
        "/api/v1/ai/call/intake",
        json={
            "caller_phone": "+998909110000",
            "transcript": "Fuqaro: Salom, internet ishlamayapti...",
            "call_ended_early": True,
            "confirmed_by_citizen": False,
        },
        headers=op,
    )
    assert draft.status_code == 201
    assert draft.json()["is_draft"] is True
    assert "first_name" in draft.json()["missing_fields"]


def test_2_official_categories_and_four_category_classification(client: TestClient):
    mgr = auth_headers(client, "manager", "Manager123!")

    cats = client.get("/api/v1/categories", headers=mgr).json()
    assert len(cats) == 4
    total_subs = sum(len(c["subcategories"]) for c in cats)
    assert total_subs == 30

    samples = [
        ("Gaz quvurida sizib chiqish va gaz ta'minoti yo'q", "CAT_JKH", "JKH_GAS"),
        ("Do'konda muddati o'tgan mahsulot sotildi", "CAT_TRADE", "TRADE_EXPIRED"),
        ("Bank kartasidan ruxsatsiz komissiya yechildi", "CAT_FIN_SOC", "FIN_BANKING"),
        ("Chalg'ituvchi yolg'on reklama banneri qo'yilgan", "CAT_ADS", "ADS_FALSE"),
    ]
    for text, exp_cat, exp_sub in samples:
        res = client.post(
            "/api/v1/complaints",
            json={
                "first_name": "Sinov",
                "last_name": "Fuqaro",
                "phone": f"+99890011{len(exp_sub)}1",
                "title": text[:60],
                "description": text,
                "auto_classify": True,
                "auto_route": True,
            },
            headers=mgr,
        )
        assert res.status_code == 201, res.text
        cid = res.json()["id"]
        det = client.get(f"/api/v1/complaints/{cid}", headers=mgr).json()
        assert det["ai_analysis"]["category_code"] == exp_cat
        assert det["ai_analysis"]["subcategory_code"] == exp_sub


def test_3_4_geographic_routing_uncertain_manual_and_inactive_org(client: TestClient):
    mgr = auth_headers(client, "manager", "Manager123!")
    dir_h = auth_headers(client, "director", "Director123!")

    # Dependent geography: Regions -> Districts -> Mahallas
    regs = client.get("/api/v1/geography/regions", headers=mgr).json()
    assert len(regs) == 14
    tash_prov = next(r for r in regs if r["code"] == "REG_TASHKENT_PROV")
    dists = client.get(f"/api/v1/geography/regions/{tash_prov['id']}/districts", headers=mgr).json()
    zangiota = next(d for d in dists if d["name_uz"] == "Zangiota tumani")
    mahs = client.get(f"/api/v1/geography/districts/{zangiota['id']}/mahallas", headers=mgr).json()
    assert len(mahs) >= 1

    # Routing test matches Zangiota electricity rule
    cats = client.get("/api/v1/categories", headers=mgr).json()
    jkh = next(c for c in cats if c["code"] == "CAT_JKH")
    elec = next(s for s in jkh["subcategories"] if s["code"] == "JKH_ELECTRICITY")
    rtest = client.post(
        "/api/v1/routing/test",
        json={
            "category_id": jkh["id"],
            "subcategory_id": elec["id"],
            "region_id": tash_prov["id"],
            "district_id": zangiota["id"],
        },
        headers=dir_h,
    ).json()
    assert rtest["routing_status"] == "ROUTED"
    assert "Zangiota" in rtest["primary_organization_name"]

    # Uncertain AI classification -> NEEDS_MANUAL_CLASSIFICATION
    unc = client.post(
        "/api/v1/ai/call/intake",
        json={
            "caller_phone": "+998907770099",
            "transcript": "Fuqaro: Ismim Olim. Muammo bor edi, keyinroq tushuntiraman.",
            "confirmed_by_citizen": True,
        },
        headers=mgr,
    ).json()
    assert unc["classification_status"] == "NEEDS_MANUAL_CLASSIFICATION"
    assert unc["status"] == "Qo'lda tekshirish kerak"


def test_5_server_side_combined_filters_and_pagination(client: TestClient):
    mgr = auth_headers(client, "manager", "Manager123!")
    regs = client.get("/api/v1/geography/regions", headers=mgr).json()
    tash_prov = next(r for r in regs if r["code"] == "REG_TASHKENT_PROV")
    cats = client.get("/api/v1/categories", headers=mgr).json()
    jkh = next(c for c in cats if c["code"] == "CAT_JKH")

    res = client.get(
        f"/api/v1/complaints?region_id={tash_prov['id']}&category_id={jkh['id']}&page=1&page_size=5",
        headers=mgr,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["page"] == 1
    assert body["page_size"] == 5
    assert "kpis" in body
    assert all(x["region_id"] == tash_prov["id"] and x["category_id"] == jkh["id"] for x in body["items"])


def test_6_7_8_9_manager_review_pdf_versions_director_approve_return_dispatch(client: TestClient):
    mgr = auth_headers(client, "manager", "Manager123!")
    dir_h = auth_headers(client, "director", "Director123!")

    # Pick seeded M-2026-1001
    items = client.get("/api/v1/complaints?q=M-2026-1001", headers=mgr).json()["items"]
    target = items[0]
    cid = target["id"]

    # Upload an attachment
    att_res = client.post(
        f"/api/v1/complaints/{cid}/attachments",
        files={"file": ("dalil.txt", b"Elektr uzilishi dalolatnomasi", "text/plain")},
        headers=mgr,
    )
    assert att_res.status_code == 201, att_res.text

    # Manager reviews, edits formal text, regenerates PDF
    orgs = client.get("/api/v1/organizations", headers=mgr).json()
    active_org = orgs[0]
    rev = client.post(
        f"/api/v1/manager/complaints/{cid}/review",
        json={
            "primary_organization_id": active_org["id"],
            "manager_edited_text": "Tahrirlangan batafsil bayon.",
            "manager_formal_text": "Rasmiy tekshiruv o‘tkazish haqida xat.",
            "internal_note": "Dalillar tekshirildi.",
            "regenerate_pdf": True,
        },
        headers=mgr,
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["pdf_version"] >= 2

    # Submit for director approval
    sub = client.post(
        f"/api/v1/manager/complaints/{cid}/submit-approval",
        json={
            "primary_organization_id": active_org["id"],
            "proposed_status": "Tasdiqlandi",
            "manager_note": "Rahbar tasdig‘iga tayyorlangan to‘liq hujjat.",
        },
        headers=mgr,
    )
    assert sub.status_code == 201, sub.text
    req_id = sub.json()["request_id"]

    # Director returns once for rework -> RETURNED, preserves document versions
    ret = client.post(
        f"/api/v1/director/approvals/{req_id}/return",
        json={"reason": "Hududiy bo‘lim nomini aniqlashtiring."},
        headers=dir_h,
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "RETURNED"

    docs_after_return = client.get(f"/api/v1/complaints/{cid}/documents", headers=mgr).json()
    assert len(docs_after_return["pdf_versions"]) >= 3

    # Manager resubmits and Director approves
    sub2 = client.post(
        f"/api/v1/manager/complaints/{cid}/submit-approval",
        json={
            "primary_organization_id": active_org["id"],
            "proposed_status": "Tasdiqlandi",
            "manager_note": "Aniqlashtirilgan variant tasdiqlash uchun yuborildi.",
        },
        headers=mgr,
    ).json()
    app_res = client.post(
        f"/api/v1/director/approvals/{sub2['request_id']}/approve",
        headers=dir_h,
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "APPROVED"
    assert app_res.json()["dispatch_status"] == "READY_FOR_DISPATCH"

    # Verify PDF opens with actual %PDF bytes
    pdf_bytes = client.get(f"/api/v1/complaints/{cid}/pdf", headers=mgr)
    assert pdf_bytes.status_code == 200
    assert pdf_bytes.content.startswith(b"%PDF-")

    # TEST 9 DISPATCH: without external EDO URL configured, stays READY_FOR_DISPATCH; manual_confirm -> DISPATCHED
    prep = client.post(
        f"/api/v1/dispatch/{cid}",
        json={"destination_system": "EDO_IJRO_UZ", "mode": "prepare"},
        headers=dir_h,
    )
    assert prep.status_code == 200
    assert prep.json()["transmission_status"] == "READY_FOR_DISPATCH"
    assert prep.json()["edo_configured"] is False

    conf = client.post(
        f"/api/v1/dispatch/{cid}",
        json={"destination_system": "EDO_IJRO_UZ", "mode": "manual_confirm", "manual_registration_number": "EDO-2026-9910"},
        headers=dir_h,
    )
    assert conf.status_code == 200
    assert conf.json()["transmission_status"] == "DISPATCHED"
    assert conf.json()["external_registration_number"] == "EDO-2026-9910"


def test_verified_phone_appeal_and_pdf(client, tmp_path, monkeypatch):
    from uuid import uuid4
    import json
    from app.identity import verify, birth_date, passport_number, SpokenIdentity
    from app.config import settings
    from app.db import SessionLocal
    from app.models import Complaint, Citizen
    from sqlalchemy import select, func

    record = {
        "personal_data": {"first_name": "Ali", "last_name": "Karimov", "middle_name": "Odilovich",
                          "full_name": "Karimov Ali Odilovich", "gender": "male", "date_of_birth": "2003-04-07"},
        "identity_document": {"series": "AD", "number": "1535353"},
        "residence": {"region": "Buxoro viloyati", "district": "G‘ijduvon", "street": "Sinov", "house": "1"},
        "additional_demo_fields": {"phone": "+998000001234", "email": "ali@example.invalid"},
    }
    record["user_id"] = "TEST-ROLLOVER"
    record["identity_document"]["pinfl_jshshir"] = "10000000000001"
    registry = tmp_path / "oneid.json"
    registry.write_text(json.dumps({"citizens": [record]}))
    monkeypatch.setattr(settings, "oneid_registry_path", registry)
    spoken = {"full_name": "Ali", "passport": "A de bir yuz ellik uch, ellik uch, ellik uch",
              "birth_date": "yettinchi aprel, ikki ming uch"}
    assert passport_number(spoken["passport"]) == "AD1535353"
    assert passport_number("adey bir yuz ellik uch ellik uuch ellik uich") == "AD1535353"
    assert passport_number("AD bir million besh yuz o'ttiz besh ming uch yuz ellik uch") == "AD1535353"
    assert passport_number("AD nol nol bir ikki uch to‘rt besh") == "AD0012345"
    assert passport_number("AD " + "yigirma besh " * 4) == "AD25252525"
    assert birth_date("ikki ming uchinchi yil yettinchi aprel") == "2003-04-07"
    assert birth_date("nol yetti nol to‘rt ikki nol nol uch") == "2003-04-07"
    assert birth_date("31.02.2003") == ""
    assert birth_date("yettinchi aprel ikki ming uch") == "2003-04-07"
    assert verify(SpokenIdentity(**(spoken | {"full_name": "Karimov"}))) == record
    op = auth_headers(client, "operator", "Operator123!")
    payload = {"identity": spoken, "caller_phone": "1001", "call_id": str(uuid4()),
               "transcript": "Do‘konda nuqsonli telefon sotildi.", "incident_location": "Chorsu bozorida"}
    def totals():
        with SessionLocal() as db:
            return tuple(db.scalar(select(func.count()).select_from(model)) for model in (Complaint, Citizen))
    before = totals()
    for change in ({"full_name": "Aziz"}, {"passport": "AD0000000"}, {"birth_date": "07.04.2002"}):
        bad = spoken | change
        assert client.post("/api/v1/ai/call/verify", json=bad, headers=op).status_code == 422
        assert client.post("/api/v1/ai/call/verified-intake", json=payload | {"identity": bad}, headers=op).status_code == 422
    assert totals() == before
    result = client.post("/api/v1/ai/call/verified-intake", json=payload, headers=op)
    assert result.status_code == 201, result.text
    receipt = result.json()
    assert receipt["pdf_status"] == "READY" and not receipt["is_draft"]
    detail = client.get("/api/v1/complaints/" + receipt["complaint_id"], headers=op).json()
    citizen = detail["citizen"]
    assert detail["incident_location"] == "Chorsu bozorida"
    assert (citizen["first_name"], citizen["last_name"], citizen["birth_date"], citizen["passport_masked"]) == (
        "Ali", "Karimov", "2003-04-07", "AD*****53")
    assert citizen["address"].endswith("Sinov, 1") and detail["call"]["caller_phone"] == "1001"
    again = client.post("/api/v1/ai/call/verified-intake", json=payload, headers=op)
    assert again.json()["complaint_id"] == receipt["complaint_id"]
    assert totals() == (before[0] + 1, before[1] + 1)
    pdf = client.get(f"/api/v1/complaints/{receipt['complaint_id']}/pdf", headers=op)
    assert pdf.content.startswith(b"%PDF")
    # An operator opening the default PDF continues to get the masked version.
    manager = auth_headers(client, "manager", "Manager123!")
    version = client.post(f"/api/v1/complaints/{receipt['complaint_id']}/generate-pdf",
                          json={"include_full_passport": True}, headers=manager)
    assert version.status_code == 200
    document_url = f"/api/v1/complaints/{receipt['complaint_id']}/pdf"
    assert client.get(document_url, params={"version": version.json()["version"]}, headers=op).status_code == 404
    assert client.get(document_url, headers=op).content == pdf.content


    # A new registry changes the passport of the same subject; reject collisions
    # on the phone number unless the previous registry attests the old document.
    previous = tmp_path / "previous.json"
    previous.write_bytes(registry.read_bytes())
    monkeypatch.setattr(settings, "oneid_previous_registry_path", previous)
    replacement = record | {"identity_document": record["identity_document"] | {"number": "3106370"}}
    updated = payload | {"call_id": str(uuid4()), "identity": spoken | {"passport": "AD3106370"}}
    registry.write_text(json.dumps({"citizens": [replacement | {"user_id": "OTHER-SUBJECT"}]}))
    assert client.post("/api/v1/ai/call/verified-intake", json=updated, headers=op).status_code == 409
    registry.write_text(json.dumps({"citizens": [replacement]}))
    saved = client.post("/api/v1/ai/call/verified-intake", json=updated, headers=op)
    assert saved.status_code == 201 and saved.json()["pdf_status"] == "READY"
    repeated = client.post("/api/v1/ai/call/verified-intake", json=updated, headers=op)
    assert repeated.json()["complaint_id"] == saved.json()["complaint_id"]
    assert totals() == (before[0] + 2, before[1] + 1)


def test_two_demo_identities_in_spoken_and_keypad_formats(tmp_path, monkeypatch):
    import json
    from fastapi import HTTPException
    from app.config import settings
    from app.identity import SpokenIdentity, verify

    def demo(name, series, number, dob):
        return {"personal_data": {"first_name": name, "last_name": name + "ov", "date_of_birth": dob},
                "identity_document": {"series": series, "number": number}}

    rows = [demo("Abdulloh", "AD", 1252525, "2003-04-07"), demo("Madina", "AA", "1000002", "1980-06-08")]
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"citizens": [*rows, {"record_type": "mentor_demo_profile", "identity_document": None, "personal_data": {}}]}))
    monkeypatch.setattr(settings, "oneid_registry_path", path)
    for idx, passport, dob in (
        (0, "adey bir yuz yigirma besh yigirmabesh yigirdma besh", "yettinchi aprel ikki ming uchinchi yil"),
        (0, "A de bir yigirma besh yigirma besh yigirma besh", "2003-yilning 7-aprelida tug‘ilganman"),
        (0, "AD 1252525", "07042003"), (0, "ad1252525", "yetti to‘rt ikki ming uch"),
        (1, "A a bir million ikki", "sakkizinchi iyun bir ming to‘qqiz yuz saksoninchi yil"),
        (1, "aaa bir million ikki", "1980-yil 8-iyun"), (1, "AA 1000002", "08061980"),
    ):
        identity = SpokenIdentity(full_name=rows[idx]["personal_data"]["first_name"], passport=passport, birth_date=dob)
        assert verify(identity) == rows[idx]
    for passport, dob in (("AD1252524", "07042003"), ("AD1252525", "04072003"),
                          ("AD1252525", "31022003"), ("DEM xato bir million ikki", "08061980")):
        with pytest.raises(HTTPException) as exc:
            verify(SpokenIdentity(full_name="Abdulloh", passport=passport, birth_date=dob))
        assert exc.value.status_code == 422

def test_only_supported_series_and_exact_spoken_aliases():
    from app.identity import passport_number
    for expected, forms in {"AD": ("ad", "a de", "ade"), "AA": ("aa", "a a", "aaa"),
                            "AB": ("ab", "a be", "abe"), "AE": ("ae", "a e"),
                            "AF": ("af", "a ef", "aef")}.items():
        for form in forms:
            assert passport_number(form + " 0012345") == expected + "0012345"
    for unknown in ("dm", "de em", "ac", "ax", "ak", "a", "a de em"):
        assert not passport_number(unknown + " 0012345")
