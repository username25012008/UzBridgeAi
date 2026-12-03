from datetime import datetime, timezone
import json
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai_engine import run_two_stage_classification
from .auth import allow
from .config import settings
from .db import get_db
from .models import (
    AuditLog,
    Call,
    Citizen,
    CitizenPersonalData,
    Complaint,
    ComplaintAIAnalysis,
    ComplaintCategory,
    ComplaintDocument,
    ComplaintDocumentVersion,
    ComplaintStatusHistory,
    ComplaintSubcategory,
    District,
    Mahalla,
    Notification,
    Organization,
    QueueEntry,
    Region,
    SystemPolicy,
    User,
)
from .pdf_service import generate_complaint_pdf
from .realtime import hub
from .routing_engine import apply_routing_to_complaint, evaluate_routing
from .schemas import AICallIntakeIn, SimulateCallIn
from .identity import SpokenIdentity, normalize, same_registry_subject, verify
from .security import decrypt_passport, encrypt_passport, mask_passport, redact_sensitive_text
from .seed import ensure_single_operator

router = APIRouter(prefix="/api/v1/ai/call", tags=["AI"])


class AudioIn(BaseModel):
    call_id: str
    audio_url: str | None = None


class DecisionIn(BaseModel):
    call_id: str
    confidence: float
    citizen_requested_operator: bool = False


def state(status: str):
    if settings.app_mode == "demo":
        return {
            "status": status,
            "mode": "demo",
            "message": "Simulated AI workflow; no live audio provider is connected.",
        }
    raise HTTPException(503, "AI/STT/TTS provider sozlanmagan")


@router.post("/answer")
def answer():
    return state("AI_ANSWERING") | {
        "greeting": (
            "Assalomu alaykum! Siz UzBridge AI iste'molchilar huquqlarini himoya qilish murojaatlar markaziga "
            "qo'ng'iroq qildingiz. Sizga qanday yordam bera olaman?"
        )
    }


@router.post("/process-audio")
def process_audio(payload: AudioIn):
    return state("TRANSCRIBING") | {"call_id": payload.call_id}


@router.post("/respond")
def respond(payload: AudioIn):
    return state("SPEAKING") | {"call_id": payload.call_id}


@router.post("/complete-complaint")
def complete(payload: AudioIn):
    return state("CREATING_COMPLAINT") | {"call_id": payload.call_id}


@router.post("/transfer-decision")
def decision(payload: DecisionIn):
    return {
        "handoff_required": payload.citizen_requested_operator or payload.confidence < settings.ai_confidence_threshold,
        "threshold": settings.ai_confidence_threshold,
    }


class VerifiedAppeal(BaseModel):
    identity: SpokenIdentity
    incident_location: str = Field(default="", max_length=255)
    call_id: UUID
    caller_phone: str = Field(pattern=r"^\+?[0-9]{2,18}$")
    transcript: str = Field(min_length=5, max_length=8000)


@router.post("/verify")
def verify_caller(identity: SpokenIdentity, user: User = Depends(allow("OPERATOR"))):
    verify(identity)
    return {"matched": True}


@router.post("/verified-intake", status_code=201)
async def verified_intake(payload: VerifiedAppeal, db: Session = Depends(get_db),
                          user: User = Depends(allow("OPERATOR"))):
    record = verify(payload.identity)
    body = payload.transcript.strip()
    if len(body) < 5:
        raise HTTPException(422, "Murojaat matni yetarli emas.")
    call_id = str(payload.call_id)
    previous = db.get(Call, call_id)
    if previous:
        prior = db.get(Complaint, previous.complaint_id)
        person = db.get(CitizenPersonalData, previous.citizen_id)
        doc = record["identity_document"]
        if (prior and person and decrypt_passport(person.encrypted_passport_number) == doc["series"] + str(doc["number"])
                and previous.caller_phone == payload.caller_phone and previous.transcription == redact_sensitive_text(body)):
            return {"complaint_number": prior.complaint_number, "complaint_id": prior.id, "pdf_status": "READY"}
        raise HTTPException(409, "Qo‘ng‘iroq raqami band.")
    person, doc, home = record["personal_data"], record["identity_document"], record["residence"]
    address = ", ".join(str(home[k]) for k in ("region", "district", "street", "house", "apartment") if home.get(k))
    region = next((r for r in db.scalars(select(Region)) if normalize(r.name_uz) == normalize(home["region"])), None)
    district = None
    if region:
        names = {normalize(home["district"]) + ending for ending in ("", " tumani", " shahri")}
        district = next((d for d in db.scalars(select(District).where(District.region_id == region.id))
                         if normalize(d.name_uz) in names), None)
    intake = AICallIntakeIn(
        caller_phone=payload.caller_phone, transcript=body, first_name=person["first_name"],
        last_name=person["last_name"], passport_number=doc["series"] + str(doc["number"]),
        gender={"male": "Erkak", "female": "Ayol"}.get(person.get("gender"), ""),
        birth_year=int(person["date_of_birth"][:4]), address=address,
        region_id=region.id if region else None, district_id=district.id if district else None,
        confirmed_by_citizen=True,
    )
    return await save_intake(intake, db, user, record=record, call_id=call_id,
                             incident_location=payload.incident_location.strip())


@router.post("/intake", status_code=201)
async def ai_call_intake(
    payload: AICallIntakeIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    return await save_intake(payload, db, user)


async def save_intake(payload, db, user, record=None, call_id=None, incident_location=""):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    op = ensure_single_operator(db)
    safe_transcript = redact_sensitive_text(payload.transcript)

    ai_res = run_two_stage_classification(
        db,
        complaint_text=safe_transcript,
        transcript=payload.transcript,
        address_text=payload.address or "",
        caller_phone=payload.caller_phone,
        explicit_region_id=payload.region_id,
        explicit_district_id=payload.district_id,
    )
    cit_ext = ai_res["citizen_extracted"]
    cmp_ext = ai_res["complaint_extracted"]
    val = ai_res["validated"]

    first_name = (payload.first_name or cit_ext.get("first_name") or "NOT_PROVIDED").strip()
    last_name = (payload.last_name or cit_ext.get("last_name") or "NOT_PROVIDED").strip()
    passport_plain = (payload.passport_number or cit_ext.get("passport_number") or "").strip()
    if passport_plain in ("NOT_PROVIDED", "UNKNOWN"):
        passport_plain = ""
    gender = payload.gender or cit_ext.get("gender") or "NOT_PROVIDED"
    birth_year = payload.birth_year or cit_ext.get("birth_year")
    employment = payload.employment_status or cit_ext.get("employment_status") or "NOT_PROVIDED"

    reg = db.get(Region, val["region_id"]) if val.get("region_id") else None
    dist = db.get(District, val["district_id"]) if val.get("district_id") else None
    mah = db.get(Mahalla, payload.mahalla_id) if payload.mahalla_id else None
    addr = payload.address or ("" if cit_ext.get("address_text") == "NOT_PROVIDED" else cit_ext.get("address_text", ""))

    full_name = " ".join(p for p in (first_name, last_name) if p and p != "NOT_PROVIDED").strip() or "Noma'lum fuqaro"
    phone = payload.caller_phone.strip()
    contact = record["additional_demo_fields"]["phone"] if record else phone
    if record:
        full_name = record["personal_data"]["full_name"]
        reg = db.get(Region, payload.region_id) if payload.region_id else None
        dist = db.get(District, payload.district_id) if payload.district_id else None

    citizen = db.scalar(select(Citizen).where(Citizen.phone == contact))
    if not citizen:
        citizen = Citizen(
            id=str(uuid4()),
            full_name=full_name,
            first_name=first_name,
            last_name=last_name,
            phone=contact,
            region_id=reg.id if reg else None,
            district_id=dist.id if dist else None,
            mahalla_id=mah.id if mah else None,
            region=reg.name_uz if reg else "",
            district=dist.name_uz if dist else "",
            mahalla=mah.name_uz if mah else "",
            address=addr,
            created_at=now,
        )
        db.add(citizen)
        db.flush()
        pd = CitizenPersonalData(
            citizen_id=citizen.id,
            first_name=first_name,
            last_name=last_name,
            encrypted_passport_number=encrypt_passport(passport_plain),
            passport_masked=mask_passport(passport_plain) if passport_plain else "NOT_PROVIDED",
            gender=gender,
            birth_year=birth_year,
            employment_status=employment,
            region_id=reg.id if reg else None,
            district_id=dist.id if dist else None,
            mahalla_id=mah.id if mah else None,
            address=addr,
            consent_given=True,
        )
        db.add(pd)
    else:
        pd = db.get(CitizenPersonalData, citizen.id)
        if record:
            stored = decrypt_passport(pd.encrypted_passport_number) if pd else ""
            if stored != passport_plain and (not pd or not same_registry_subject(record, stored, pd)):
                raise HTTPException(409, "Bazadagi telefon boshqa shaxsga biriktirilgan.")
        if not pd:
            pd = CitizenPersonalData(citizen_id=citizen.id)
            db.add(pd)
        if passport_plain:
            pd.encrypted_passport_number = encrypt_passport(passport_plain)
            pd.passport_masked = mask_passport(passport_plain)
        if first_name != "NOT_PROVIDED":
            citizen.first_name = first_name
            pd.first_name = first_name
        if last_name != "NOT_PROVIDED":
            citizen.last_name = last_name
            pd.last_name = last_name
        if first_name != "NOT_PROVIDED" or last_name != "NOT_PROVIDED":
            citizen.full_name = full_name
        if reg:
            citizen.region_id = reg.id
            citizen.region = reg.name_uz
            pd.region_id = reg.id
        if dist:
            citizen.district_id = dist.id
            citizen.district = dist.name_uz
            pd.district_id = dist.id

    if record:
        person, home = record["personal_data"], record["residence"]
        citizen.middle_name = pd.middle_name = person.get("middle_name", "")
        citizen.full_name = full_name
        citizen.region, citizen.district = home["region"], home["district"]
        citizen.region_id = pd.region_id = payload.region_id
        citizen.district_id = pd.district_id = payload.district_id
        citizen.address = pd.address = addr
        citizen.email = record["additional_demo_fields"].get("email", "")
        pd.street, pd.house, pd.apartment = (str(home.get(k) or "") for k in ("street", "house", "apartment"))
        pd.birth_date, pd.birth_year, pd.gender = person["date_of_birth"], payload.birth_year, payload.gender
        pd.employment_status = "Ko‘rsatilmagan"
    missing: list[str] = []
    if first_name == "NOT_PROVIDED":
        missing.append("first_name")
    if last_name == "NOT_PROVIDED":
        missing.append("last_name")
    if not reg and not citizen.region:
        missing.append("region")
    if not dist and not citizen.district:
        missing.append("district")
    policy = db.get(SystemPolicy, "require_passport_number")
    if policy and policy.value == "true" and not passport_plain and (not pd or not pd.encrypted_passport_number):
        missing.append("passport_number")

    safe_title = redact_sensitive_text(cmp_ext.get("complaint_title") or "AI murojaati")
    safe_original_text = redact_sensitive_text(cmp_ext.get("original_complaint_text") or safe_transcript)
    safe_summary = redact_sensitive_text(val["summary"])

    call = Call(
        id=call_id or str(uuid4()),
        caller_phone=phone,
        citizen_id=citizen.id,
        status="ENDED_EARLY" if payload.call_ended_early else ("TRANSFERRING_TO_OPERATOR" if payload.transfer_to_operator else "COMPLETED"),
        language=payload.language,
        ai_handled=True,
        transferred_to_operator=payload.transfer_to_operator,
        transfer_reason=payload.transfer_reason,
        transcription=safe_transcript,
        ai_summary=safe_summary,
        started_at=now,
        ended_at=None if payload.transfer_to_operator else now,
    )
    db.add(call)
    db.flush()

    needs_manual = bool(val["needs_manual_classification"])
    routing_res = evaluate_routing(
        db,
        category_id=val.get("category_id"),
        subcategory_id=val.get("subcategory_id"),
        region_id=reg.id if reg else None,
        district_id=dist.id if dist else None,
        secondary_category_codes=val.get("secondary_category_codes"),
    )

    is_draft = payload.call_ended_early or not payload.confirmed_by_citizen
    if is_draft:
        cmp_status = "Yangi"
    elif needs_manual:
        cmp_status = "Qo'lda tekshirish kerak"
    elif routing_res["routing_status"] == "NEEDS_ORGANIZATION_REVIEW":
        cmp_status = "Tashkilot belgilanmagan"
    else:
        cmp_status = "AI tomonidan qabul qilindi"

    cmp_num = f"M-{now:%Y}-{uuid4().hex[:6].upper()}"
    complaint = Complaint(
        id=str(uuid4()),
        complaint_number=cmp_num,
        citizen_id=citizen.id,
        call_id=call.id,
        category_id=val.get("category_id"),
        subcategory_id=val.get("subcategory_id"),
        complaint_type="Shikoyat",
        title=safe_title,
        description=safe_original_text,
        original_complaint_text=safe_original_text,
        incident_date=cmp_ext.get("incident_date", ""),
        payment_amount=cmp_ext.get("payment_amount", ""),
        incident_location=incident_location,
        requested_resolution=cmp_ext.get("requested_resolution", ""),
        category=val["category"],
        subcategory=val["subcategory"],
        priority=val["priority"],
        status=cmp_status,
        sentiment=val["sentiment"],
        region_id=reg.id if reg else None,
        district_id=dist.id if dist else None,
        mahalla_id=mah.id if mah else None,
        original_address_text=addr,
        classification_status="NEEDS_MANUAL_CLASSIFICATION" if needs_manual else "AI_CLASSIFIED",
        source="AI_CALL",
        is_draft=is_draft,
        missing_fields=json.dumps(missing),
        assigned_operator_id=op.id,
        ai_summary=safe_summary,
        is_demo=(settings.app_mode == "demo"),
        created_at=now,
        updated_at=now,
    )
    db.add(complaint)
    db.flush()
    call.complaint_id = complaint.id

    apply_routing_to_complaint(db, complaint, routing_res, actor_id=user.id, method="RULE_ENGINE")
    db.add(
        ComplaintAIAnalysis(
            id=str(uuid4()),
            complaint_id=complaint.id,
            provider_name=ai_res["provider_name"],
            model_name=ai_res["model_name"],
            raw_json=json.dumps(ai_res["raw"], ensure_ascii=False),
            validated_json=json.dumps(val, ensure_ascii=False),
            category_code=val["category_code"],
            subcategory_code=val["subcategory_code"],
            confidence=val["confidence"],
            sentiment=val["sentiment"],
            priority=val["priority"],
            keywords=json.dumps(val["keywords"], ensure_ascii=False),
            recommended_action=val["recommended_action"],
            routing_reason=val["routing_reason"],
            summary=val["summary"],
            needs_manual_classification=needs_manual,
        )
    )
    db.add(
        ComplaintStatusHistory(
            id=str(uuid4()),
            complaint_id=complaint.id,
            previous_status="",
            new_status=cmp_status,
            actor_id=user.id,
            actor_role=user.role,
            reason="AI qo‘ng‘iroq qabuli",
            created_at=now,
        )
    )

    pdf_status = "NOT_GENERATED"
    if not is_draft:
        doc = ComplaintDocument(
            id=str(uuid4()),
            complaint_id=complaint.id,
            version=1,
            file_name=f"{complaint.complaint_number}_v1.pdf",
            generation_status="GENERATING",
        )
        db.add(doc)
        db.flush()
        org_obj = db.get(Organization, complaint.primary_organization_id) if complaint.primary_organization_id else None
        pdf_path = generate_complaint_pdf(
            complaint,
            citizen,
            call,
            doc,
            personal_data=pd,
            organization=org_obj,
            passport_display=pd.passport_masked if pd else "NOT_PROVIDED",
            version_stage="ORIGINAL_AI",
        )
        doc.storage_path = str(pdf_path)
        doc.file_size = pdf_path.stat().st_size
        doc.generation_status = "READY"
        pdf_status = "READY"
        db.add(
            ComplaintDocumentVersion(
                id=str(uuid4()),
                complaint_id=complaint.id,
                document_id=doc.id,
                version=1,
                version_stage="ORIGINAL_AI",
                file_name=doc.file_name,
                storage_path=doc.storage_path,
                file_size=doc.file_size,
                created_by=user.id,
                includes_full_passport=False,
            )
        )

    queued = False
    if payload.transfer_to_operator:
        queued = op.availability_status != "ONLINE" or op.active_call_id is not None
        call.status = "QUEUED" if queued else "TRANSFERRING_TO_OPERATOR"
        db.add(
            QueueEntry(
                id=str(uuid4()),
                call_id=call.id,
                priority=val["priority"],
                status="WAITING",
                entered_at=now,
            )
        )
        if op.user_id:
            db.add(
                Notification(
                    id=str(uuid4()),
                    recipient_user_id=op.user_id,
                    title="Navbatda yangi qo‘ng‘iroq" if queued else "Kiruvchi AI qo‘ng‘iroq",
                    description=f"{citizen.full_name} ({phone}) — {complaint.complaint_number}",
                    notification_type="operator.call.incoming",
                    related_complaint_id=complaint.id,
                    is_read=False,
                    created_at=now,
                )
            )

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=user.id,
            actor_role=user.role,
            action="AI_CALL_INTAKE_COMPLETED",
            entity_type="complaint",
            entity_id=complaint.id,
            details=f"number={cmp_num}; draft={is_draft}; manual={needs_manual}; routing={routing_res['routing_status']}",
            created_at=now,
        )
    )
    db.commit()

    await hub.emit("complaint.created", {"complaint_id": complaint.id, "complaint_number": cmp_num})
    await hub.emit(
        "complaint.ai.classified",
        {"complaint_id": complaint.id, "confidence": val["confidence"], "needs_manual": needs_manual},
    )
    await hub.emit(
        "complaint.routed",
        {"complaint_id": complaint.id, "routing_status": routing_res["routing_status"]},
    )
    if needs_manual or routing_res["routing_status"] == "NEEDS_ORGANIZATION_REVIEW":
        await hub.emit("complaint.needs_manual_review", {"complaint_id": complaint.id}, target_roles=("REGIONAL_MANAGER",))
    if pdf_status == "READY":
        await hub.emit("complaint.pdf.ready", {"complaint_id": complaint.id})
    if payload.transfer_to_operator:
        await hub.emit(
            "operator.call.incoming",
            {
                "call_id": call.id,
                "caller_name": citizen.full_name,
                "phone": phone,
                "complaint_id": complaint.id,
                "complaint_number": cmp_num,
                "priority": val["priority"],
                "reason": payload.transfer_reason or "AI operatorga uzatdi",
                "ai_summary": val["summary"],
                "transcription": safe_transcript,
                "pdf_status": pdf_status,
                "queued": queued,
            },
            target_roles=("OPERATOR",),
        )

    return {
        "call_id": call.id,
        "complaint_id": complaint.id,
        "complaint_number": cmp_num,
        "status": complaint.status,
        "is_draft": is_draft,
        "missing_fields": missing,
        "classification_status": complaint.classification_status,
        "routing_status": complaint.routing_status,
        "primary_organization_id": complaint.primary_organization_id,
        "pdf_status": pdf_status,
        "transferred_to_operator": payload.transfer_to_operator,
        "queued": queued,
        "ai_validated": val,
        "routing": routing_res,
    }


@router.post("/simulate-handoff", status_code=201)
async def simulate_handoff(
    payload: SimulateCallIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    if settings.app_mode != "demo" and not settings.asterisk_ari_url:
        raise HTTPException(503, "AI/Asterisk integratsiyasi sozlanmagan")

    transcript = (
        f"AI: Assalomu alaykum! Siz UzBridge AI iste'molchilar huquqlarini himoya qilish murojaatlar markaziga qo'ng'iroq qildingiz.\n"
        f"Fuqaro ({payload.citizen_name}): Assalomu alaykum. Mening ismim {payload.citizen_name}, manzilim {payload.region}, {payload.district}. {payload.description}\n"
        f"AI: Ma'lumotlaringiz qayd etildi. Sizni operatorga ulayman."
    )
    parts = payload.citizen_name.strip().split()
    fn = parts[0] if parts else "Noma'lum"
    ln = " ".join(parts[1:]) if len(parts) > 1 else "NOT_PROVIDED"
    reg = db.scalar(select(Region).where(Region.name_uz == payload.region))
    dist = db.scalar(select(District).where(District.name_uz == payload.district))

    intake_res = await ai_call_intake(
        AICallIntakeIn(
            caller_phone=payload.phone,
            language="uz",
            transcript=transcript,
            first_name=fn,
            last_name=ln,
            region_id=reg.id if reg else None,
            district_id=dist.id if dist else None,
            confirmed_by_citizen=True,
            call_ended_early=False,
            transfer_to_operator=True,
            transfer_reason=payload.transfer_reason,
        ),
        db=db,
        user=user,
    )
    waiting_count = db.scalar(select(func.count(QueueEntry.id)).where(QueueEntry.status == "WAITING")) or 0
    return {
        "call_id": intake_res["call_id"],
        "complaint_id": intake_res["complaint_id"],
        "complaint_number": intake_res["complaint_number"],
        "status": "QUEUED" if intake_res["queued"] else "TRANSFERRING_TO_OPERATOR",
        "queued": intake_res["queued"],
        "waiting_count": waiting_count,
        "pdf_status": intake_res["pdf_status"],
        "demo": settings.app_mode == "demo",
    }
