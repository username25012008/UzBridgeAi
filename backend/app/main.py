from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, desc, func, select, update
from sqlalchemy.orm import Session

from .ai_engine import run_two_stage_classification
from .ai_routes import router as ai_router
from .auth import (
    allow,
    allow_with_query_token,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    verify_password,
)
from .config import settings
from .db import Base, engine, get_db
from .dispatch_service import execute_dispatch
from .models import (
    COMPLAINT_STATUSES,
    OPERATOR_STATUSES,
    ApprovalHistory,
    ApprovalRequest,
    AuditLog,
    Call,
    Citizen,
    CitizenPersonalData,
    Complaint,
    ComplaintAIAnalysis,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintDispatch,
    ComplaintDocument,
    ComplaintDocumentVersion,
    ComplaintNote,
    ComplaintStatusHistory,
    ComplaintSubcategory,
    DirectorProfile,
    District,
    Mahalla,
    Notification,
    Operator,
    OperatorProfile,
    Organization,
    QueueEntry,
    Region,
    RegionalManagerProfile,
    RoutingDecision,
    SystemPolicy,
    User,
)
from .realtime import hub
from .routes_domain import create_pdf_version, router as domain_router
from .routing_engine import apply_routing_to_complaint, evaluate_routing
from .schemas import (
    ApprovalIn,
    CitizenIn,
    ComplaintIn,
    GeneratePdfIn,
    HandoffIn,
    LoginIn,
    MuteIn,
    OperatorNoteIn,
    ProfileUpdateIn,
    RefreshIn,
    RejectIn,
    StatusIn,
)
from .security import encrypt_passport, mask_passport
from .seed import ensure_single_operator, run_seed


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    run_seed()
    yield


app = FastAPI(title="UzBridge AI API", version="3.0", lifespan=lifespan)
app.include_router(ai_router)
app.include_router(domain_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

optional_bearer = HTTPBearer(auto_error=False)


def write_audit(
    db: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: str,
    details: str = "",
) -> None:
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else "",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            created_at=utcnow(),
        )
    )


def build_profile_payload(user: User, db: Session) -> dict:
    base = {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "last_login": user.last_login,
    }
    if user.role == "OPERATOR":
        p = db.get(OperatorProfile, user.id)
        op = ensure_single_operator(db, user)
        base["profile"] = {
            "extension": p.extension if p else op.extension,
            "availability_status": op.availability_status,
            "max_operator_seats": settings.max_operator_seats,
        }
    elif user.role == "REGIONAL_MANAGER":
        p = db.get(RegionalManagerProfile, user.id)
        base["profile"] = {
            "department": p.department if p else "Hududiy murojaatlar boshqarmasi",
            "region": p.region if p else "Toshkent shahri",
        }
    elif user.role == "DIRECTOR":
        p = db.get(DirectorProfile, user.id)
        base["profile"] = {
            "position": p.position if p else "Bosh direktor",
            "department": p.department if p else "Markaziy boshqaruv",
        }
    return base


def complaint_summary_dict(c: Complaint, db: Session) -> dict:
    doc = db.scalar(
        select(ComplaintDocument)
        .where(ComplaintDocument.complaint_id == c.id)
        .order_by(desc(ComplaintDocument.version))
    )
    citizen = db.get(Citizen, c.citizen_id) if c.citizen_id else None
    pd = db.get(CitizenPersonalData, c.citizen_id) if c.citizen_id else None
    op = db.get(Operator, c.assigned_operator_id) if c.assigned_operator_id else None
    org = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    reg = db.get(Region, c.region_id) if c.region_id else None
    dist = db.get(District, c.district_id) if c.district_id else None
    latest_req = db.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.complaint_id == c.id)
        .order_by(desc(ApprovalRequest.created_at))
    )
    notes_count = db.scalar(select(func.count(ComplaintNote.id)).where(ComplaintNote.complaint_id == c.id)) or 0
    return {
        "id": c.id,
        "complaint_number": c.complaint_number,
        "citizen_id": c.citizen_id,
        "citizen_name": citizen.full_name if citizen else "Noma'lum fuqaro",
        "citizen_phone": citizen.phone if citizen else "",
        "citizen_passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
        "citizen_region": reg.name_uz if reg else (citizen.region if citizen else ""),
        "citizen_district": dist.name_uz if dist else (citizen.district if citizen else ""),
        "region_id": c.region_id,
        "district_id": c.district_id,
        "mahalla_id": c.mahalla_id,
        "call_id": c.call_id,
        "category_id": c.category_id,
        "subcategory_id": c.subcategory_id,
        "complaint_type": c.complaint_type,
        "title": c.title,
        "description": c.description,
        "category": c.category,
        "subcategory": c.subcategory,
        "priority": c.priority,
        "status": c.status,
        "sentiment": c.sentiment,
        "primary_organization_id": c.primary_organization_id,
        "primary_organization_name": org.short_name if org else "Belgilanmagan",
        "primary_organization_official_name": org.official_name if org else "",
        "assignment_status": c.assignment_status,
        "classification_status": c.classification_status,
        "routing_status": c.routing_status,
        "dispatch_status": c.dispatch_status,
        "source": c.source,
        "is_draft": c.is_draft,
        "assigned_operator_id": c.assigned_operator_id,
        "assigned_operator_name": op.name if op else "UzBridge operatori",
        "ai_summary": c.ai_summary,
        "is_demo": c.is_demo,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "pdf_status": doc.generation_status if doc else "NOT_GENERATED",
        "pdf_version": doc.version if doc else 0,
        "latest_approval_status": latest_req.approval_status if latest_req else None,
        "pending_request_id": latest_req.id if latest_req and latest_req.approval_status == "PENDING_APPROVAL" else None,
        "pending_proposed_status": latest_req.proposed_status if latest_req and latest_req.approval_status == "PENDING_APPROVAL" else None,
        "notes_count": notes_count,
    }


def serialize_approval_request(r: ApprovalRequest, db: Session) -> dict:
    c = db.get(Complaint, r.complaint_id)
    citizen = db.get(Citizen, c.citizen_id) if c and c.citizen_id else None
    org = db.get(Organization, c.primary_organization_id) if c and c.primary_organization_id else None
    submitter = db.get(User, r.submitted_by)
    reviewer = db.get(User, r.reviewed_by) if r.reviewed_by else None
    return {
        "id": r.id,
        "complaint_id": r.complaint_id,
        "complaint_number": c.complaint_number if c else "",
        "complaint_title": c.title if c else "",
        "complaint_category": c.category if c else "",
        "complaint_subcategory": c.subcategory if c else "",
        "complaint_priority": c.priority if c else "",
        "official_complaint_status": c.status if c else "",
        "primary_organization_name": org.official_name if org else "Belgilanmagan",
        "citizen_name": citizen.full_name if citizen else "",
        "citizen_phone": citizen.phone if citizen else "",
        "citizen_region": citizen.region if citizen else "",
        "citizen_district": citizen.district if citizen else "",
        "submitted_by": r.submitted_by,
        "submitted_by_name": submitter.full_name if submitter else "",
        "current_status": r.current_status,
        "proposed_status": r.proposed_status,
        "manager_note": r.manager_note,
        "approval_status": r.approval_status,
        "reviewed_by": r.reviewed_by,
        "reviewed_by_name": reviewer.full_name if reviewer else None,
        "reviewed_at": r.reviewed_at,
        "rejection_reason": r.rejection_reason,
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


def enrich_call(c: Call, db: Session, queue_entry: QueueEntry | None = None) -> dict:
    citizen = db.get(Citizen, c.citizen_id) if c.citizen_id else None
    complaint = db.get(Complaint, c.complaint_id) if c.complaint_id else None
    doc = (
        db.scalar(
            select(ComplaintDocument)
            .where(ComplaintDocument.complaint_id == complaint.id)
            .order_by(desc(ComplaintDocument.version))
        )
        if complaint
        else None
    )
    notes = (
        db.scalars(
            select(ComplaintNote)
            .where(ComplaintNote.complaint_id == complaint.id)
            .order_by(desc(ComplaintNote.created_at))
        ).all()
        if complaint
        else []
    )
    return {
        "id": c.id,
        "call_id": c.id,
        "phone": c.caller_phone,
        "caller_phone": c.caller_phone,
        "caller_name": citizen.full_name if citizen else "Noma'lum fuqaro",
        "citizen_id": c.citizen_id,
        "region": citizen.region if citizen else "",
        "district": citizen.district if citizen else "",
        "status": c.status,
        "language": c.language,
        "ai_handled": c.ai_handled,
        "transferred_to_operator": c.transferred_to_operator,
        "transfer_reason": c.transfer_reason,
        "transcription": c.transcription,
        "summary": c.ai_summary,
        "ai_summary": c.ai_summary,
        "is_muted": c.is_muted,
        "duration_seconds": c.duration_seconds,
        "started_at": c.started_at,
        "ended_at": c.ended_at,
        "priority": queue_entry.priority if queue_entry else (complaint.priority if complaint else "O‘rta"),
        "queue_status": queue_entry.status if queue_entry else None,
        "complaint_id": c.complaint_id,
        "complaint_number": complaint.complaint_number if complaint else None,
        "complaint_title": complaint.title if complaint else None,
        "complaint_category": complaint.category if complaint else None,
        "complaint_subcategory": complaint.subcategory if complaint else None,
        "complaint_status": complaint.status if complaint else None,
        "complaint_description": complaint.description if complaint else None,
        "pdf_status": doc.generation_status if doc else "NOT_GENERATED",
        "notes": [
            {
                "id": n.id,
                "content": n.content,
                "author_role": n.author_role,
                "note_type": n.note_type,
                "created_at": n.created_at,
            }
            for n in notes
        ],
        "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo",
    }


def _operator_can_access_complaint(complaint: Complaint, db: Session) -> bool:
    op = ensure_single_operator(db)
    if complaint.assigned_operator_id == op.id:
        return True
    if complaint.call_id:
        c = db.get(Call, complaint.call_id)
        if c and (c.transferred_to_operator or c.handled_by_user_id or op.active_call_id == c.id):
            return True
    return False


# ---------------- AUTH ----------------


@app.post("/api/v1/auth/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username.strip()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Login yoki parol noto‘g‘ri")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Foydalanuvchi hisobi faol emas")
    user.last_login = utcnow()
    write_audit(db, user, "AUTH_LOGIN", "user", user.id, f"role={user.role}")
    db.commit()
    db.refresh(user)
    profile = build_profile_payload(user, db)
    return {
        "access_token": create_access_token(user),
        "refresh_token": create_refresh_token(user),
        "token_type": "bearer",
        "role": user.role,
        "user": profile,
    }


@app.get("/api/v1/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_profile_payload(user, db)


@app.post("/api/v1/auth/refresh")
def refresh(
    payload: RefreshIn | None = None,
    creds: HTTPAuthorizationCredentials | None = Depends(optional_bearer),
    db: Session = Depends(get_db),
):
    raw_token = payload.refresh_token if payload and payload.refresh_token else (creds.credentials if creds else None)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Yangilash tokeni topilmadi")
    decoded = decode_token(raw_token)
    if decoded.get("type") not in ("refresh", "access"):
        raise HTTPException(status_code=401, detail="Token turi noto‘g‘ri")
    user = db.get(User, decoded["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Foydalanuvchi faol emas")
    return {
        "access_token": create_access_token(user),
        "refresh_token": create_refresh_token(user),
        "token_type": "bearer",
        "role": user.role,
        "user": build_profile_payload(user, db),
    }


@app.post("/api/v1/auth/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    write_audit(db, user, "AUTH_LOGOUT", "user", user.id)
    db.commit()
    return {"status": "ok"}


# ---------------- PROFILE ----------------


@app.get("/api/v1/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_profile_payload(user, db)


@app.patch("/api/v1/profile")
def update_profile(
    payload: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        user.updated_at = utcnow()
    if user.role == "OPERATOR":
        op = ensure_single_operator(db, user)
        if payload.full_name is not None:
            op.name = user.full_name
    elif user.role == "REGIONAL_MANAGER":
        prof = db.get(RegionalManagerProfile, user.id)
        if not prof:
            prof = RegionalManagerProfile(user_id=user.id)
            db.add(prof)
        if payload.department is not None:
            prof.department = payload.department.strip()
        if payload.region is not None:
            prof.region = payload.region.strip()
    elif user.role == "DIRECTOR":
        prof = db.get(DirectorProfile, user.id)
        if not prof:
            prof = DirectorProfile(user_id=user.id)
            db.add(prof)
        if payload.position is not None:
            prof.position = payload.position.strip()
        if payload.department is not None:
            prof.department = payload.department.strip()

    write_audit(db, user, "PROFILE_UPDATED", "user", user.id)
    db.commit()
    db.refresh(user)
    return build_profile_payload(user, db)


# ---------------- HEALTH ----------------


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "mode": settings.app_mode,
        "telephony_connected": bool(settings.asterisk_ari_url),
        "database": "postgresql" if settings.database_url.startswith("postgresql") else "sqlite_fallback",
        "max_operator_seats": settings.max_operator_seats,
        "ai_provider": settings.ai_provider,
    }


# ---------------- CITIZENS ----------------


@app.get("/api/v1/citizens")
def list_citizens(
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    citizens = db.scalars(select(Citizen).order_by(desc(Citizen.created_at))).all()
    out = []
    for c in citizens:
        pd = db.get(CitizenPersonalData, c.id)
        cmp_count = db.scalar(select(func.count(Complaint.id)).where(Complaint.citizen_id == c.id)) or 0
        resolved_count = (
            db.scalar(
                select(func.count(Complaint.id)).where(
                    and_(Complaint.citizen_id == c.id, Complaint.status == "Hal etildi")
                )
            )
            or 0
        )
        call_count = db.scalar(select(func.count(Call.id)).where(Call.citizen_id == c.id)) or 0
        out.append(
            {
                "id": c.id,
                "full_name": c.full_name,
                "first_name": c.first_name or (pd.first_name if pd else ""),
                "last_name": c.last_name or (pd.last_name if pd else ""),
                "phone": c.phone,
                "passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
                "gender": pd.gender if pd else "Ko'rsatilmagan",
                "birth_date": pd.birth_date if pd else None,
                "birth_year": pd.birth_year if pd else None,
                "employment_status": pd.employment_status if pd else "Ko'rsatilmagan",
                "region_id": c.region_id,
                "district_id": c.district_id,
                "mahalla_id": c.mahalla_id,
                "region": c.region,
                "district": c.district,
                "mahalla": c.mahalla,
                "address": c.address,
                "email": c.email,
                "created_at": c.created_at,
                "complaints_count": cmp_count,
                "resolved_count": resolved_count,
                "calls_count": call_count,
            }
        )
    return out


@app.post("/api/v1/citizens", status_code=201)
def create_citizen(
    payload: CitizenIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR")),
):
    existing = db.scalar(select(Citizen).where(Citizen.phone == payload.phone.strip()))
    if existing:
        raise HTTPException(status_code=409, detail="Bu telefon raqami bilan fuqaro allaqachon mavjud")
    fn = payload.first_name.strip() or (payload.full_name.split()[0] if payload.full_name.strip() else "NOT_PROVIDED")
    ln = payload.last_name.strip() or (" ".join(payload.full_name.split()[1:]) if len(payload.full_name.split()) > 1 else "NOT_PROVIDED")
    full_name = payload.full_name.strip() or f"{fn} {ln}".strip()
    reg = db.get(Region, payload.region_id) if payload.region_id else None
    dist = db.get(District, payload.district_id) if payload.district_id else None
    mah = db.get(Mahalla, payload.mahalla_id) if payload.mahalla_id else None

    c = Citizen(
        id=str(uuid4()),
        full_name=full_name,
        first_name=fn,
        last_name=ln,
        middle_name=payload.middle_name.strip(),
        phone=payload.phone.strip(),
        region_id=reg.id if reg else None,
        district_id=dist.id if dist else None,
        mahalla_id=mah.id if mah else None,
        region=reg.name_uz if reg else payload.region.strip(),
        district=dist.name_uz if dist else payload.district.strip(),
        mahalla=mah.name_uz if mah else payload.mahalla.strip(),
        address=payload.address.strip(),
        email=payload.email.strip(),
        created_at=utcnow(),
    )
    db.add(c)
    db.flush()
    db.add(
        CitizenPersonalData(
            citizen_id=c.id,
            first_name=fn,
            last_name=ln,
            middle_name=payload.middle_name.strip(),
            encrypted_passport_number=encrypt_passport(payload.passport_number),
            passport_masked=mask_passport(payload.passport_number) if payload.passport_number.strip() else "NOT_PROVIDED",
            gender=payload.gender,
            birth_year=payload.birth_year,
            employment_status=payload.employment_status,
            region_id=c.region_id,
            district_id=c.district_id,
            mahalla_id=c.mahalla_id,
            street=payload.street,
            house=payload.house,
            apartment=payload.apartment,
            address=c.address,
            consent_given=payload.consent_given,
        )
    )
    write_audit(db, user, "CITIZEN_CREATED", "citizen", c.id, c.full_name)
    db.commit()
    db.refresh(c)
    return {
        "id": c.id,
        "full_name": c.full_name,
        "phone": c.phone,
        "passport_masked": mask_passport(payload.passport_number) if payload.passport_number.strip() else "NOT_PROVIDED",
        "region": c.region,
        "district": c.district,
        "email": c.email,
        "created_at": c.created_at,
        "complaints_count": 0,
        "resolved_count": 0,
        "calls_count": 0,
    }


# ---------------- COMPLAINTS (PAGINATION, FILTERS, CREATION, PDF) ----------------


@app.get("/api/v1/complaints")
def list_complaints(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=200),
    date_preset: str | None = Query(default=None),  # today | yesterday | 7d | 30d | custom
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    region_id: str | None = Query(default=None),
    district_id: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    subcategory_id: str | None = Query(default=None),
    organization_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    assignment_status: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    all_rows = db.scalars(select(Complaint).order_by(desc(Complaint.created_at))).all()
    if user.role == "OPERATOR":
        all_rows = [c for c in all_rows if _operator_can_access_complaint(c, db)]

    now = utcnow()
    today_str = now.strftime("%Y-%m-%d")

    # Compute KPI metrics from DB records accessible to this user
    all_summaries = [complaint_summary_dict(c, db) for c in all_rows]
    kpis = {
        "total_complaints": len(all_summaries),
        "today_complaints": sum(1 for x in all_summaries if str(x["created_at"])[:10] == today_str),
        "new_complaints": sum(1 for x in all_summaries if x["status"] in ("Yangi", "AI tomonidan qabul qilindi")),
        "ai_classified": sum(1 for x in all_summaries if x["classification_status"] == "AI_CLASSIFIED"),
        "routed_to_org": sum(1 for x in all_summaries if bool(x["primary_organization_id"])),
        "pending_approval": sum(1 for x in all_summaries if x["latest_approval_status"] == "PENDING_APPROVAL"),
        "in_progress": sum(
            1
            for x in all_summaries
            if x["status"] in ("Ko‘rib chiqilmoqda", "Menedjer ko'rib chiqmoqda", "Jarayonda", "Tashkilotga yuborildi", "Tegishli tashkilotga yuborildi")
        ),
        "resolved": sum(1 for x in all_summaries if x["status"] in ("Hal etildi", "Yopildi")),
    }

    # Apply date presets
    eff_from = date_from
    eff_to = date_to
    if date_preset == "today":
        eff_from = today_str
        eff_to = today_str
    elif date_preset == "yesterday":
        yest = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        eff_from = yest
        eff_to = yest
    elif date_preset == "7d":
        eff_from = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    elif date_preset == "30d":
        eff_from = (now - timedelta(days=30)).strftime("%Y-%m-%d")

    filtered = all_summaries
    if eff_from:
        filtered = [x for x in filtered if str(x["created_at"])[:10] >= eff_from]
    if eff_to:
        filtered = [x for x in filtered if str(x["created_at"])[:10] <= eff_to]
    if region_id and region_id != "ALL":
        filtered = [x for x in filtered if x["region_id"] == region_id]
    if district_id and district_id != "ALL":
        filtered = [x for x in filtered if x["district_id"] == district_id]
    if category_id and category_id != "ALL":
        filtered = [x for x in filtered if x["category_id"] == category_id]
    if subcategory_id and subcategory_id != "ALL":
        filtered = [x for x in filtered if x["subcategory_id"] == subcategory_id]
    if organization_id and organization_id != "ALL":
        filtered = [x for x in filtered if x["primary_organization_id"] == organization_id]
    if status and status != "ALL":
        filtered = [x for x in filtered if x["status"] == status]
    if priority and priority != "ALL":
        filtered = [x for x in filtered if x["priority"] == priority]
    if assignment_status and assignment_status != "ALL":
        filtered = [x for x in filtered if x["assignment_status"] == assignment_status]
    if approval_status and approval_status != "ALL":
        filtered = [x for x in filtered if x["latest_approval_status"] == approval_status]
    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            x
            for x in filtered
            if needle
            in f"{x['complaint_number']} {x['citizen_name']} {x['citizen_phone']} {x['category']} {x['subcategory']} {x['primary_organization_name']} {x['title']} {x['description']}".lower()
        ]

    # Sort
    reverse = sort_dir != "asc"
    if sort_by in ("complaint_number", "citizen_name", "status", "priority", "created_at"):
        filtered.sort(key=lambda x: str(x.get(sort_by) or ""), reverse=reverse)

    total = len(filtered)
    total_pages = max(1, (total + page_size - 1) // page_size)
    start = (page - 1) * page_size
    items = filtered[start : start + page_size]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "kpis": kpis,
    }


@app.post("/api/v1/complaints", status_code=201)
async def create_complaint(
    payload: ComplaintIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    now = utcnow()
    policy_passport = db.get(SystemPolicy, "require_passport_number")
    if (
        policy_passport
        and policy_passport.value == "true"
        and not payload.is_draft
        and not payload.passport_number.strip()
        and not payload.citizen_id
    ):
        raise HTTPException(status_code=422, detail="Tizim siyosatiga ko‘ra pasport/ID raqami majburiy")

    citizen = db.get(Citizen, payload.citizen_id) if payload.citizen_id else None
    if not citizen and payload.phone.strip():
        citizen = db.scalar(select(Citizen).where(Citizen.phone == payload.phone.strip()))

    reg = db.get(Region, payload.region_id) if payload.region_id else None
    dist = db.get(District, payload.district_id) if payload.district_id else None
    mah = db.get(Mahalla, payload.mahalla_id) if payload.mahalla_id else None
    full_address = payload.address.strip() or ", ".join(
        p for p in (payload.street, payload.house, payload.apartment) if p.strip()
    )

    if not citizen:
        if not payload.phone.strip():
            raise HTTPException(status_code=422, detail="Telefon raqami majburiy")
        fn = payload.first_name.strip() or (payload.citizen_name.split()[0] if payload.citizen_name.strip() else "NOT_PROVIDED")
        ln = payload.last_name.strip() or (" ".join(payload.citizen_name.split()[1:]) if len(payload.citizen_name.split()) > 1 else "NOT_PROVIDED")
        full_name = payload.citizen_name.strip() or f"{fn} {ln}".strip()
        citizen = Citizen(
            id=str(uuid4()),
            full_name=full_name,
            first_name=fn,
            last_name=ln,
            middle_name=payload.middle_name.strip(),
            phone=payload.phone.strip(),
            region_id=reg.id if reg else None,
            district_id=dist.id if dist else None,
            mahalla_id=mah.id if mah else None,
            region=reg.name_uz if reg else payload.region.strip(),
            district=dist.name_uz if dist else payload.district.strip(),
            mahalla=mah.name_uz if mah else payload.mahalla.strip(),
            address=full_address,
            created_at=now,
        )
        db.add(citizen)
        db.flush()
        db.add(
            CitizenPersonalData(
                citizen_id=citizen.id,
                first_name=fn,
                last_name=ln,
                middle_name=payload.middle_name.strip(),
                encrypted_passport_number=encrypt_passport(payload.passport_number),
                passport_masked=mask_passport(payload.passport_number) if payload.passport_number.strip() else "NOT_PROVIDED",
                gender=payload.gender,
                birth_year=payload.birth_year,
                employment_status=payload.employment_status,
                region_id=citizen.region_id,
                district_id=citizen.district_id,
                mahalla_id=citizen.mahalla_id,
                street=payload.street,
                house=payload.house,
                apartment=payload.apartment,
                address=full_address,
                consent_given=payload.consent_given,
            )
        )
    else:
        pd = db.get(CitizenPersonalData, citizen.id)
        if pd and payload.passport_number.strip():
            pd.encrypted_passport_number = encrypt_passport(payload.passport_number)
            pd.passport_masked = mask_passport(payload.passport_number)

    op = ensure_single_operator(db)
    cat_obj = db.get(ComplaintCategory, payload.category_id) if payload.category_id else None
    sub_obj = db.get(ComplaintSubcategory, payload.subcategory_id) if payload.subcategory_id else None
    if sub_obj and not cat_obj:
        cat_obj = db.get(ComplaintCategory, sub_obj.category_id)

    ai_res = None
    if payload.auto_classify:
        ai_res = run_two_stage_classification(
            db,
            complaint_text=payload.description,
            address_text=full_address,
            caller_phone=citizen.phone,
            explicit_region_id=reg.id if reg else citizen.region_id,
            explicit_district_id=dist.id if dist else citizen.district_id,
            explicit_category_id=cat_obj.id if cat_obj else None,
            explicit_subcategory_id=sub_obj.id if sub_obj else None,
        )
        val = ai_res["validated"]
        if not cat_obj and val.get("category_id"):
            cat_obj = db.get(ComplaintCategory, val["category_id"])
        if not sub_obj and val.get("subcategory_id"):
            sub_obj = db.get(ComplaintSubcategory, val["subcategory_id"])
        if not reg and val.get("region_id"):
            reg = db.get(Region, val["region_id"])
        if not dist and val.get("district_id"):
            dist = db.get(District, val["district_id"])

    c = Complaint(
        id=str(uuid4()),
        complaint_number=f"M-{now:%Y}-{uuid4().hex[:6].upper()}",
        citizen_id=citizen.id,
        call_id=payload.call_id,
        category_id=cat_obj.id if cat_obj else None,
        subcategory_id=sub_obj.id if sub_obj else None,
        complaint_type=payload.complaint_type,
        title=payload.title.strip(),
        description=payload.description.strip(),
        original_complaint_text=payload.description.strip(),
        incident_date=payload.incident_date,
        incident_location=payload.incident_location,
        target_entity_name=payload.target_entity_name,
        payment_amount=payload.payment_amount,
        requested_resolution=payload.requested_resolution,
        additional_info=payload.additional_info,
        category=cat_obj.name_uz if cat_obj else (payload.category or "Boshqa murojaatlar"),
        subcategory=sub_obj.name_uz if sub_obj else payload.subcategory,
        priority=payload.priority,
        status="Yangi",
        sentiment=ai_res["validated"]["sentiment"] if ai_res else "Neytral",
        region_id=reg.id if reg else citizen.region_id,
        district_id=dist.id if dist else citizen.district_id,
        mahalla_id=mah.id if mah else citizen.mahalla_id,
        original_address_text=full_address,
        source=payload.source,
        is_draft=payload.is_draft,
        classification_status=(
            "NEEDS_MANUAL_CLASSIFICATION"
            if ai_res and ai_res["validated"]["needs_manual_classification"]
            else ("AI_CLASSIFIED" if ai_res else "PENDING")
        ),
        assigned_operator_id=op.id,
        ai_summary=ai_res["validated"]["summary"] if ai_res else payload.title.strip(),
        is_demo=payload.is_demo or (settings.app_mode == "demo"),
        created_at=now,
        updated_at=now,
    )
    db.add(c)
    db.flush()

    if ai_res:
        val = ai_res["validated"]
        db.add(
            ComplaintAIAnalysis(
                id=str(uuid4()),
                complaint_id=c.id,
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
                needs_manual_classification=val["needs_manual_classification"],
            )
        )

    if payload.primary_organization_id:
        org = db.get(Organization, payload.primary_organization_id)
        if org and org.is_active:
            c.primary_organization_id = org.id
            c.secondary_organization_ids = json.dumps(payload.secondary_organization_ids)
            c.responsible_department = org.responsible_department
            c.assignment_status = "ASSIGNED"
            c.routing_status = "ROUTED"
            db.add(
                RoutingDecision(
                    id=str(uuid4()),
                    complaint_id=c.id,
                    primary_organization_id=org.id,
                    secondary_organization_ids=c.secondary_organization_ids,
                    assignment_method="MANAGER_OVERRIDE",
                    routing_status="ROUTED",
                    confidence=1.0,
                    explanation=f"Ro‘yxatdan o‘tkazishda '{org.short_name}' tanlandi.",
                    decided_by=user.id,
                )
            )
    elif payload.auto_route:
        r_res = evaluate_routing(
            db,
            category_id=c.category_id,
            subcategory_id=c.subcategory_id,
            region_id=c.region_id,
            district_id=c.district_id,
            secondary_category_codes=ai_res["validated"].get("secondary_category_codes") if ai_res else None,
        )
        apply_routing_to_complaint(db, c, r_res, actor_id=user.id, method="RULE_ENGINE")
        if r_res["routing_status"] == "NEEDS_ORGANIZATION_REVIEW" and not payload.is_draft:
            c.status = "Tashkilot belgilanmagan"

    db.add(
        ComplaintStatusHistory(
            id=str(uuid4()),
            complaint_id=c.id,
            previous_status="",
            new_status=c.status,
            actor_id=user.id,
            actor_role=user.role,
            reason="Murojaat ro‘yxatga olindi",
            created_at=now,
        )
    )

    if payload.generate_pdf and not payload.is_draft:
        create_pdf_version(db, c, stage="ORIGINAL_AI", user=user)

    write_audit(db, user, "COMPLAINT_CREATED", "complaint", c.id, c.complaint_number)
    db.commit()
    db.refresh(c)
    out = complaint_summary_dict(c, db)
    await hub.emit("complaint.created", out)
    return out


@app.get("/api/v1/complaints/{complaint_id}")
def get_complaint(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if user.role == "OPERATOR" and not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Bu murojaatga kirish ruxsati yo‘q")

    base = complaint_summary_dict(c, db)
    citizen = db.get(Citizen, c.citizen_id) if c.citizen_id else None
    pd = db.get(CitizenPersonalData, c.citizen_id) if c.citizen_id else None
    call_obj = db.get(Call, c.call_id) if c.call_id else None
    primary_org = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    sec_ids = json.loads(c.secondary_organization_ids or "[]")
    sec_orgs = [db.get(Organization, sid) for sid in sec_ids]

    docs = db.scalars(
        select(ComplaintDocument)
        .where(ComplaintDocument.complaint_id == c.id)
        .order_by(desc(ComplaintDocument.version))
    ).all()
    doc_versions = db.scalars(
        select(ComplaintDocumentVersion)
        .where(ComplaintDocumentVersion.complaint_id == c.id)
        .order_by(desc(ComplaintDocumentVersion.version))
    ).all()
    attachments = db.scalars(
        select(ComplaintAttachment)
        .where(ComplaintAttachment.complaint_id == c.id)
        .order_by(desc(ComplaintAttachment.created_at))
    ).all()
    ai_latest = db.scalar(
        select(ComplaintAIAnalysis)
        .where(ComplaintAIAnalysis.complaint_id == c.id)
        .order_by(desc(ComplaintAIAnalysis.created_at))
    )
    routing_decisions = db.scalars(
        select(RoutingDecision)
        .where(RoutingDecision.complaint_id == c.id)
        .order_by(desc(RoutingDecision.created_at))
    ).all()
    status_history = db.scalars(
        select(ComplaintStatusHistory)
        .where(ComplaintStatusHistory.complaint_id == c.id)
        .order_by(desc(ComplaintStatusHistory.created_at))
    ).all()
    dispatches = db.scalars(
        select(ComplaintDispatch)
        .where(ComplaintDispatch.complaint_id == c.id)
        .order_by(desc(ComplaintDispatch.created_at))
    ).all()
    notes = db.scalars(
        select(ComplaintNote)
        .where(ComplaintNote.complaint_id == c.id)
        .order_by(desc(ComplaintNote.created_at))
    ).all()
    reqs = db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.complaint_id == c.id)
        .order_by(desc(ApprovalRequest.created_at))
    ).all()
    hist = db.scalars(
        select(ApprovalHistory)
        .where(ApprovalHistory.complaint_id == c.id)
        .order_by(desc(ApprovalHistory.created_at))
    ).all()

    base.update(
        {
            "original_complaint_text": c.original_complaint_text or c.description,
            "manager_edited_text": c.manager_edited_text,
            "manager_formal_text": c.manager_formal_text,
            "incident_date": c.incident_date,
            "incident_location": c.incident_location,
            "target_entity_name": c.target_entity_name,
            "payment_amount": c.payment_amount,
            "requested_resolution": c.requested_resolution,
            "additional_info": c.additional_info,
            "original_address_text": c.original_address_text,
            "responsible_department": c.responsible_department,
            "returned_reason": c.returned_reason,
            "missing_fields": json.loads(c.missing_fields or "[]"),
            "citizen": {
                "id": citizen.id,
                "full_name": citizen.full_name,
                "first_name": citizen.first_name or (pd.first_name if pd else ""),
                "last_name": citizen.last_name or (pd.last_name if pd else ""),
                "phone": citizen.phone,
                "passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
                "has_passport": bool(pd and pd.encrypted_passport_number),
                "gender": pd.gender if pd else "Ko'rsatilmagan",
                "birth_date": pd.birth_date if pd else None,
                "birth_year": pd.birth_year if pd else None,
                "employment_status": pd.employment_status if pd else "Ko'rsatilmagan",
                "region": citizen.region,
                "district": citizen.district,
                "mahalla": citizen.mahalla,
                "address": citizen.address or (pd.address if pd else ""),
                "email": citizen.email,
            }
            if citizen
            else None,
            "primary_organization": {
                "id": primary_org.id,
                "code": primary_org.code,
                "official_name": primary_org.official_name,
                "short_name": primary_org.short_name,
                "org_type": primary_org.org_type,
                "responsible_department": primary_org.responsible_department,
                "is_demo": primary_org.is_demo,
            }
            if primary_org
            else None,
            "secondary_organizations": [
                {"id": o.id, "official_name": o.official_name, "short_name": o.short_name}
                for o in sec_orgs
                if o
            ],
            "ai_analysis": {
                "provider_name": ai_latest.provider_name,
                "model_name": ai_latest.model_name,
                "category_code": ai_latest.category_code,
                "subcategory_code": ai_latest.subcategory_code,
                "confidence": ai_latest.confidence,
                "sentiment": ai_latest.sentiment,
                "priority": ai_latest.priority,
                "keywords": json.loads(ai_latest.keywords or "[]"),
                "recommended_action": ai_latest.recommended_action,
                "routing_reason": ai_latest.routing_reason,
                "summary": ai_latest.summary,
                "needs_manual_classification": ai_latest.needs_manual_classification,
                "created_at": ai_latest.created_at,
            }
            if ai_latest
            else None,
            "routing_decisions": [
                {
                    "id": d.id,
                    "assignment_method": d.assignment_method,
                    "routing_status": d.routing_status,
                    "confidence": d.confidence,
                    "explanation": d.explanation,
                    "created_at": d.created_at,
                }
                for d in routing_decisions
            ],
            "call": {
                "id": call_obj.id,
                "caller_phone": call_obj.caller_phone,
                "transcription": call_obj.transcription,
                "ai_summary": call_obj.ai_summary,
                "transfer_reason": call_obj.transfer_reason,
                "started_at": call_obj.started_at,
                "duration_seconds": call_obj.duration_seconds,
            }
            if call_obj
            else None,
            "documents": [
                {
                    "id": d.id,
                    "version": d.version,
                    "file_name": d.file_name,
                    "generation_status": d.generation_status,
                    "file_size": d.file_size,
                    "created_at": d.created_at,
                }
                for d in docs
            ],
            "document_versions": [
                {
                    "id": v.id,
                    "version": v.version,
                    "version_stage": v.version_stage,
                    "file_name": v.file_name,
                    "file_size": v.file_size,
                    "created_at": v.created_at,
                    "url": f"/api/v1/complaints/{c.id}/pdf?version={v.version}",
                }
                for v in doc_versions
            ],
            "attachments": [
                {
                    "id": a.id,
                    "file_name": a.file_name,
                    "mime_type": a.mime_type,
                    "file_size": a.file_size,
                    "scan_status": a.scan_status,
                    "created_at": a.created_at,
                }
                for a in attachments
            ],
            "dispatches": [
                {
                    "id": dp.id,
                    "destination_system": dp.destination_system,
                    "external_registration_number": dp.external_registration_number,
                    "transmission_status": dp.transmission_status,
                    "response_payload": dp.response_payload,
                    "error_details": dp.error_details,
                    "dispatched_at": dp.dispatched_at,
                    "created_at": dp.created_at,
                }
                for dp in dispatches
            ],
            "status_history": [
                {
                    "id": sh.id,
                    "previous_status": sh.previous_status,
                    "new_status": sh.new_status,
                    "actor_role": sh.actor_role,
                    "reason": sh.reason,
                    "created_at": sh.created_at,
                }
                for sh in status_history
            ],
            "notes": [
                {
                    "id": n.id,
                    "content": n.content,
                    "author_id": n.author_id,
                    "author_name": (db.get(User, n.author_id).full_name if db.get(User, n.author_id) else n.author_role),
                    "author_role": n.author_role,
                    "note_type": n.note_type,
                    "created_at": n.created_at,
                }
                for n in notes
            ],
            "approval_requests": [serialize_approval_request(r, db) for r in reqs],
            "approval_history": [
                {
                    "id": h.id,
                    "approval_request_id": h.approval_request_id,
                    "action": h.action,
                    "actor_id": h.actor_id,
                    "actor_name": (db.get(User, h.actor_id).full_name if db.get(User, h.actor_id) else ""),
                    "actor_role": (db.get(User, h.actor_id).role if db.get(User, h.actor_id) else ""),
                    "previous_status": h.previous_status,
                    "new_status": h.new_status,
                    "comment": h.comment,
                    "created_at": h.created_at,
                }
                for h in hist
            ],
        }
    )
    return base


@app.post("/api/v1/complaints/{complaint_id}/operator-notes", status_code=201)
async def add_operator_note(
    complaint_id: str,
    payload: OperatorNoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Bu murojaatga izoh qo‘shish ruxsati yo‘q")
    note = ComplaintNote(
        id=str(uuid4()),
        complaint_id=c.id,
        call_id=payload.call_id or c.call_id,
        author_id=user.id,
        author_role=user.role,
        note_type="OPERATOR_NOTE",
        content=payload.content.strip(),
        created_at=utcnow(),
    )
    db.add(note)
    write_audit(db, user, "OPERATOR_NOTE_ADDED", "complaint", c.id, note.content[:120])
    db.commit()
    return {
        "id": note.id,
        "complaint_id": c.id,
        "content": note.content,
        "author_name": user.full_name,
        "author_role": user.role,
        "note_type": note.note_type,
        "created_at": note.created_at,
    }


@app.post("/api/v1/complaints/{complaint_id}/generate-pdf")
async def generate_pdf(
    complaint_id: str,
    payload: GeneratePdfIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if user.role == "OPERATOR" and not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Ruxsat yo‘q")

    stage = payload.stage if payload else "MANAGER_REVIEWED"
    inc_passport = bool(payload and payload.include_full_passport)
    await hub.emit("complaint_pdf_generating", {"complaint_id": c.id})
    try:
        doc = create_pdf_version(db, c, stage=stage, user=user, include_full_passport=inc_passport)
        write_audit(db, user, "COMPLAINT_PDF_GENERATED", "complaint", c.id, doc.file_name)
        db.commit()
        await hub.emit("complaint.pdf.ready", {"complaint_id": c.id, "document_id": doc.id, "version": doc.version})
        await hub.emit("complaint_pdf_ready", {"complaint_id": c.id, "document_id": doc.id})
        return {
            "status": "READY",
            "document_id": doc.id,
            "version": doc.version,
            "url": f"/api/v1/complaints/{c.id}/pdf",
        }
    except Exception as exc:
        db.rollback()
        await hub.emit("complaint_pdf_failed", {"complaint_id": c.id, "error": str(exc)})
        raise HTTPException(status_code=500, detail="PDF yaratib bo‘lmadi")


@app.get("/api/v1/complaints/{complaint_id}/pdf/status")
def pdf_status(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if user.role == "OPERATOR" and not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Ruxsat yo‘q")
    doc = db.scalar(
        select(ComplaintDocument)
        .where(ComplaintDocument.complaint_id == complaint_id)
        .order_by(desc(ComplaintDocument.version))
    )
    return {
        "status": doc.generation_status if doc else "NOT_GENERATED",
        "version": doc.version if doc else 0,
        "error": doc.error if doc else "",
        "file_name": doc.file_name if doc else None,
    }


def _document_for(complaint_id: str, db: Session, version: int | None = None, *, masked_only: bool = False) -> ComplaintDocument:
    stmt = select(ComplaintDocument).where(
        ComplaintDocument.complaint_id == complaint_id,
        ComplaintDocument.generation_status == "READY",
    )
    if masked_only:
        private = select(ComplaintDocumentVersion.document_id).where(ComplaintDocumentVersion.includes_full_passport.is_(True))
        stmt = stmt.where(ComplaintDocument.id.not_in(private))
    if version is not None:
        stmt = stmt.where(ComplaintDocument.version == version)
    doc = db.scalar(stmt.order_by(desc(ComplaintDocument.version)))
    if not doc or not Path(doc.storage_path).exists():
        raise HTTPException(status_code=404, detail="PDF hali yaratilmagan")
    return doc


@app.get("/api/v1/complaints/{complaint_id}/pdf")
def view_pdf(
    complaint_id: str,
    version: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(allow_with_query_token("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if user.role == "OPERATOR" and not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Ruxsat yo‘q")
    doc = _document_for(complaint_id, db, version=version, masked_only=user.role == "OPERATOR")
    return FileResponse(
        doc.storage_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{doc.file_name}"'},
    )


@app.get("/api/v1/complaints/{complaint_id}/pdf/download")
def download_pdf(
    complaint_id: str,
    version: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(allow_with_query_token("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")
    if user.role == "OPERATOR" and not _operator_can_access_complaint(c, db):
        raise HTTPException(status_code=403, detail="Ruxsat yo‘q")
    doc = _document_for(complaint_id, db, version=version, masked_only=user.role == "OPERATOR")
    return FileResponse(doc.storage_path, media_type="application/pdf", filename=doc.file_name)


# ---------------- REGIONAL MANAGER APPROVAL SUBMISSIONS ----------------


@app.post("/api/v1/complaints/{complaint_id}/approval-requests", status_code=201)
async def submit_approval(
    complaint_id: str,
    payload: ApprovalIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    if payload.proposed_status not in COMPLAINT_STATUSES:
        raise HTTPException(status_code=422, detail="Noto‘g‘ri murojaat holati tanlandi")
    note_text = payload.manager_note.strip()
    if len(note_text) < 3:
        raise HTTPException(status_code=422, detail="Menejer izohi kamida 3 ta belgidan iborat bo‘lishi kerak")

    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Murojaat topilmadi")

    existing_pending = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.complaint_id == c.id,
            ApprovalRequest.approval_status == "PENDING_APPROVAL",
        )
    )
    if existing_pending:
        raise HTTPException(
            status_code=409,
            detail="Ushbu murojaat bo‘yicha rahbar tasdig‘ida turgan so‘rov allaqachon mavjud",
        )

    now = utcnow()
    req = ApprovalRequest(
        id=str(uuid4()),
        complaint_id=c.id,
        submitted_by=user.id,
        current_status=c.status,
        proposed_status=payload.proposed_status,
        manager_note=note_text,
        approval_status="PENDING_APPROVAL",
        created_at=now,
        updated_at=now,
    )
    db.add(req)
    db.flush()

    db.add(
        ApprovalHistory(
            id=str(uuid4()),
            approval_request_id=req.id,
            complaint_id=c.id,
            action="SUBMITTED",
            actor_id=user.id,
            previous_status=c.status,
            new_status=payload.proposed_status,
            comment=note_text,
            created_at=now,
        )
    )

    directors = db.scalars(select(User).where(User.role == "DIRECTOR", User.is_active == True)).all()
    for d in directors:
        db.add(
            Notification(
                id=str(uuid4()),
                recipient_user_id=d.id,
                title="Yangi tasdiqlash so‘rovi",
                description=f"{c.complaint_number} ({c.status} -> {payload.proposed_status}): {note_text}",
                notification_type="approval.request.created",
                related_complaint_id=c.id,
                related_approval_id=req.id,
                is_read=False,
                created_at=now,
            )
        )

    write_audit(
        db,
        user,
        "APPROVAL_REQUEST_CREATED",
        "approval_request",
        req.id,
        f"complaint={c.complaint_number}; current={c.status}; proposed={payload.proposed_status}",
    )
    db.commit()
    db.refresh(req)

    serialized = serialize_approval_request(req, db)
    await hub.emit("approval.request.created", serialized, target_roles=("DIRECTOR", "REGIONAL_MANAGER"))
    await hub.emit("complaint.approval.submitted", serialized, target_roles=("DIRECTOR", "REGIONAL_MANAGER"))
    return serialized


@app.get("/api/v1/manager/approval-requests")
def manager_requests(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    stmt = select(ApprovalRequest).where(ApprovalRequest.submitted_by == user.id)
    if status:
        stmt = stmt.where(ApprovalRequest.approval_status == status)
    rows = db.scalars(stmt.order_by(desc(ApprovalRequest.created_at))).all()
    return [serialize_approval_request(r, db) for r in rows]


@app.get("/api/v1/manager/approval-requests/{request_id}")
def manager_request_detail(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(status_code=404, detail="So‘rov topilmadi")
    if r.submitted_by != user.id:
        raise HTTPException(status_code=403, detail="Bu so‘rovga kirish ruxsati yo‘q")
    detail = serialize_approval_request(r, db)
    hist = db.scalars(
        select(ApprovalHistory)
        .where(ApprovalHistory.approval_request_id == r.id)
        .order_by(desc(ApprovalHistory.created_at))
    ).all()
    detail["history"] = [
        {
            "id": h.id,
            "action": h.action,
            "actor_id": h.actor_id,
            "previous_status": h.previous_status,
            "new_status": h.new_status,
            "comment": h.comment,
            "created_at": h.created_at,
        }
        for h in hist
    ]
    return detail


@app.post("/api/v1/manager/approval-requests/{request_id}/cancel")
async def manager_cancel_request(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(status_code=404, detail="So‘rov topilmadi")
    if r.submitted_by != user.id:
        raise HTTPException(status_code=403, detail="Bu so‘rovni bekor qilish ruxsati yo‘q")

    now = utcnow()
    res = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == request_id, ApprovalRequest.approval_status == "PENDING_APPROVAL")
        .values(approval_status="CANCELLED", updated_at=now)
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Faqat kutilayotgan so‘rovni bekor qilish mumkin")

    db.add(
        ApprovalHistory(
            id=str(uuid4()),
            approval_request_id=r.id,
            complaint_id=r.complaint_id,
            action="CANCELLED",
            actor_id=user.id,
            previous_status=r.current_status,
            new_status=r.current_status,
            comment="Hududiy menejer tomonidan bekor qilindi",
            created_at=now,
        )
    )
    write_audit(db, user, "APPROVAL_REQUEST_CANCELLED", "approval_request", r.id)
    db.commit()
    return {"status": "CANCELLED", "id": r.id}


# ---------------- DIRECTOR APPROVAL CENTER & ANALYTICS ----------------


@app.get("/api/v1/director/approvals")
def director_approvals(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    proposed_status: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    stmt = select(ApprovalRequest).order_by(desc(ApprovalRequest.created_at))
    if status and status != "ALL":
        stmt = stmt.where(ApprovalRequest.approval_status == status)
    if proposed_status and proposed_status != "ALL":
        stmt = stmt.where(ApprovalRequest.proposed_status == proposed_status)

    rows = db.scalars(stmt).all()
    items = [serialize_approval_request(r, db) for r in rows]

    if category and category != "ALL":
        items = [x for x in items if x["complaint_category"] == category]
    if date_from:
        items = [x for x in items if str(x["created_at"])[:10] >= date_from]
    if date_to:
        items = [x for x in items if str(x["created_at"])[:10] <= date_to]
    if q:
        needle = q.lower().strip()
        items = [
            x
            for x in items
            if needle
            in f"{x['id']} {x['complaint_number']} {x['citizen_name']} {x['manager_note']} {x['complaint_title']} {x['primary_organization_name']}".lower()
        ]
    return items


@app.get("/api/v1/director/approvals/{request_id}")
def director_approval_detail(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(status_code=404, detail="Tasdiqlash so‘rovi topilmadi")
    c = db.get(Complaint, r.complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Bog‘liq murojaat topilmadi")

    citizen = db.get(Citizen, c.citizen_id) if c.citizen_id else None
    pd = db.get(CitizenPersonalData, c.citizen_id) if c.citizen_id else None
    call_obj = db.get(Call, c.call_id) if c.call_id else None
    org_obj = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    submitter = db.get(User, r.submitted_by)
    reviewer = db.get(User, r.reviewed_by) if r.reviewed_by else None

    docs = db.scalars(
        select(ComplaintDocument)
        .where(ComplaintDocument.complaint_id == c.id)
        .order_by(desc(ComplaintDocument.version))
    ).all()
    attachments = db.scalars(
        select(ComplaintAttachment).where(ComplaintAttachment.complaint_id == c.id)
    ).all()
    hist = db.scalars(
        select(ApprovalHistory)
        .where(ApprovalHistory.complaint_id == c.id)
        .order_by(desc(ApprovalHistory.created_at))
    ).all()
    notes = db.scalars(
        select(ComplaintNote)
        .where(ComplaintNote.complaint_id == c.id)
        .order_by(desc(ComplaintNote.created_at))
    ).all()
    all_reqs = db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.complaint_id == c.id)
        .order_by(desc(ApprovalRequest.created_at))
    ).all()

    history_entries = []
    for h in hist:
        actor = db.get(User, h.actor_id)
        history_entries.append(
            {
                "id": h.id,
                "approval_request_id": h.approval_request_id,
                "action": h.action,
                "actor_name": actor.full_name if actor else "",
                "actor_role": actor.role if actor else "",
                "previous_status": h.previous_status,
                "new_status": h.new_status,
                "comment": h.comment,
                "created_at": h.created_at,
            }
        )

    latest_doc = docs[0] if docs else None
    return {
        "request": serialize_approval_request(r, db),
        "citizen": {
            "id": citizen.id,
            "full_name": citizen.full_name,
            "first_name": citizen.first_name,
            "last_name": citizen.last_name,
            "birth_date": pd.birth_date if pd else None,
            "birth_year": pd.birth_year if pd else None,
            "phone": citizen.phone,
            "passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
            "region": citizen.region,
            "district": citizen.district,
            "mahalla": citizen.mahalla,
            "address": citizen.address,
            "email": citizen.email,
        }
        if citizen
        else None,
        "complaint": {
            "id": c.id,
            "complaint_number": c.complaint_number,
            "title": c.title,
            "description": c.original_complaint_text or c.description,
            "manager_edited_text": c.manager_edited_text,
            "manager_formal_text": c.manager_formal_text,
            "category": c.category,
            "subcategory": c.subcategory,
            "priority": c.priority,
            "official_status": c.status,
            "dispatch_status": c.dispatch_status,
            "primary_organization_name": org_obj.official_name if org_obj else "Belgilanmagan",
            "sentiment": c.sentiment,
            "created_at": c.created_at,
            "ai_summary": c.ai_summary,
            "is_demo": c.is_demo,
        },
        "manager_request": {
            "id": r.id,
            "manager_name": submitter.full_name if submitter else "",
            "manager_note": r.manager_note,
            "current_status": r.current_status,
            "proposed_status": r.proposed_status,
            "approval_status": r.approval_status,
            "rejection_reason": r.rejection_reason,
            "reviewed_by_name": reviewer.full_name if reviewer else None,
            "reviewed_at": r.reviewed_at,
            "created_at": r.created_at,
        },
        "documents": {
            "pdf_status": latest_doc.generation_status if latest_doc else "NOT_GENERATED",
            "pdf_url": f"/api/v1/complaints/{c.id}/pdf",
            "items": [
                {
                    "id": d.id,
                    "version": d.version,
                    "file_name": d.file_name,
                    "generation_status": d.generation_status,
                    "file_size": d.file_size,
                    "created_at": d.created_at,
                }
                for d in docs
            ],
            "attachments": [
                {
                    "id": a.id,
                    "file_name": a.file_name,
                    "mime_type": a.mime_type,
                    "file_size": a.file_size,
                    "created_at": a.created_at,
                }
                for a in attachments
            ],
            "ai_summary": c.ai_summary,
            "transcription": call_obj.transcription if call_obj else "",
            "call_id": call_obj.id if call_obj else None,
        },
        "history": {
            "approval_history": history_entries,
            "notes": [
                {
                    "id": n.id,
                    "content": n.content,
                    "author_role": n.author_role,
                    "note_type": n.note_type,
                    "created_at": n.created_at,
                }
                for n in notes
            ],
            "requests": [serialize_approval_request(x, db) for x in all_reqs],
        },
    }


@app.post("/api/v1/director/approvals/{request_id}/approve")
async def approve(
    request_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(status_code=404, detail="So‘rov topilmadi")
    if r.submitted_by == user.id:
        raise HTTPException(status_code=403, detail="O‘z yuborgan so‘rovni tasdiqlash mumkin emas")

    now = utcnow()
    res = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == request_id, ApprovalRequest.approval_status == "PENDING_APPROVAL")
        .values(
            approval_status="APPROVED",
            reviewed_by=user.id,
            reviewed_at=now,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="So‘rov allaqachon ko‘rib chiqilgan")

    db.expire_all()
    r = db.get(ApprovalRequest, request_id)
    c = db.get(Complaint, r.complaint_id)
    previous = c.status
    c.status = r.proposed_status
    c.updated_at = now

    db.add(
        ComplaintStatusHistory(
            id=str(uuid4()),
            complaint_id=c.id,
            previous_status=previous,
            new_status=c.status,
            actor_id=user.id,
            actor_role=user.role,
            reason="Direktor tomonidan tasdiqlandi",
            created_at=now,
        )
    )
    db.add(
        ComplaintNote(
            id=str(uuid4()),
            complaint_id=c.id,
            author_id=r.submitted_by,
            author_role="REGIONAL_MANAGER",
            note_type="MANAGER_NOTE",
            content=r.manager_note,
            created_at=now,
        )
    )
    db.add(
        ApprovalHistory(
            id=str(uuid4()),
            approval_request_id=r.id,
            complaint_id=c.id,
            action="APPROVED",
            actor_id=user.id,
            previous_status=previous,
            new_status=c.status,
            comment=r.manager_note,
            created_at=now,
        )
    )

    # Generate final DIRECTOR_APPROVED PDF version & official dispatch record
    doc = create_pdf_version(db, c, stage="DIRECTOR_APPROVED", user=user)
    org = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    dispatch = execute_dispatch(db, c, org, destination_system="EDO_IJRO_UZ", actor=user, mode="prepare")

    db.add(
        Notification(
            id=str(uuid4()),
            recipient_user_id=r.submitted_by,
            title="Qayd tasdiqlandi",
            description=f"{c.complaint_number} bo‘yicha taklif etilgan '{c.status}' holati direktor tomonidan tasdiqlandi ({dispatch.transmission_status}).",
            notification_type="approval.request.approved",
            related_complaint_id=c.id,
            related_approval_id=r.id,
            is_read=False,
            created_at=now,
        )
    )
    write_audit(
        db,
        user,
        "APPROVAL_REQUEST_APPROVED",
        "approval_request",
        r.id,
        f"complaint={c.complaint_number}; {previous} -> {c.status}; dispatch={dispatch.transmission_status}",
    )
    db.commit()

    payload = {
        "request_id": r.id,
        "complaint_id": c.id,
        "complaint_number": c.complaint_number,
        "previous_status": previous,
        "complaint_status": c.status,
        "approval_status": "APPROVED",
        "dispatch_status": dispatch.transmission_status,
        "pdf_version": doc.version,
    }
    await hub.emit("approval.request.approved", payload, target_roles=("REGIONAL_MANAGER", "DIRECTOR"))
    await hub.emit("complaint.approved", payload, target_roles=("REGIONAL_MANAGER", "DIRECTOR"))
    await hub.emit("complaint.status.changed", payload)
    await hub.emit("complaint.pdf.ready", {"complaint_id": c.id, "version": doc.version})
    return {
        "status": "APPROVED",
        "complaint_status": c.status,
        "request_id": r.id,
        "dispatch_status": dispatch.transmission_status,
        "pdf_version": doc.version,
    }


@app.post("/api/v1/director/approvals/{request_id}/reject")
async def reject(
    request_id: str,
    payload: RejectIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="Rad etish sababi kamida 3 ta belgidan iborat bo‘lishi kerak")

    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(status_code=404, detail="So‘rov topilmadi")
    if r.submitted_by == user.id:
        raise HTTPException(status_code=403, detail="O‘z yuborgan so‘rovni rad etish mumkin emas")

    now = utcnow()
    res = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == request_id, ApprovalRequest.approval_status == "PENDING_APPROVAL")
        .values(
            approval_status="REJECTED",
            reviewed_by=user.id,
            reviewed_at=now,
            rejection_reason=reason,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="So‘rov allaqachon ko‘rib chiqilgan")

    db.expire_all()
    r = db.get(ApprovalRequest, request_id)
    c = db.get(Complaint, r.complaint_id)

    db.add(
        ApprovalHistory(
            id=str(uuid4()),
            approval_request_id=r.id,
            complaint_id=r.complaint_id,
            action="REJECTED",
            actor_id=user.id,
            previous_status=c.status if c else "",
            new_status=c.status if c else "",
            comment=reason,
            created_at=now,
        )
    )
    db.add(
        Notification(
            id=str(uuid4()),
            recipient_user_id=r.submitted_by,
            title="Qayd rad etildi",
            description=f"{c.complaint_number if c else r.complaint_id} bo‘yicha so‘rov rad etildi. Sabab: {reason}",
            notification_type="approval.request.rejected",
            related_complaint_id=r.complaint_id,
            related_approval_id=r.id,
            is_read=False,
            created_at=now,
        )
    )
    write_audit(
        db,
        user,
        "APPROVAL_REQUEST_REJECTED",
        "approval_request",
        r.id,
        f"complaint={c.complaint_number if c else r.complaint_id}; reason={reason}",
    )
    db.commit()

    ws_payload = {
        "request_id": r.id,
        "complaint_id": r.complaint_id,
        "complaint_number": c.complaint_number if c else "",
        "reason": reason,
        "approval_status": "REJECTED",
        "complaint_status": c.status if c else "",
    }
    await hub.emit("approval.request.rejected", ws_payload, target_roles=("REGIONAL_MANAGER", "DIRECTOR"))
    await hub.emit("complaint.rejected", ws_payload, target_roles=("REGIONAL_MANAGER", "DIRECTOR"))
    return {"status": "REJECTED", "request_id": r.id, "reason": reason, "complaint_status": c.status if c else ""}


@app.get("/api/v1/director/dashboard")
def director_dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    complaints = db.scalars(select(Complaint)).all()
    requests = db.scalars(select(ApprovalRequest)).all()
    return {
        "total_complaints": len(complaints),
        "pending_approvals": sum(1 for x in requests if x.approval_status == "PENDING_APPROVAL"),
        "approved_requests": sum(1 for x in requests if x.approval_status == "APPROVED"),
        "rejected_requests": sum(1 for x in requests if x.approval_status == "REJECTED"),
        "in_progress_complaints": sum(
            1
            for x in complaints
            if x.status
            in (
                "Ko‘rib chiqilmoqda",
                "Menedjer ko'rib chiqmoqda",
                "Qo‘shimcha ma'lumot kerak",
                "Tegishli tashkilotga yuborildi",
                "Tashkilotga yuborildi",
                "Jarayonda",
            )
        ),
        "resolved_complaints": sum(1 for x in complaints if x.status in ("Hal etildi", "Yopildi")),
        "demo_complaints_count": sum(1 for x in complaints if x.is_demo),
        "real_complaints_count": sum(1 for x in complaints if not x.is_demo),
        "data_source": "postgresql" if settings.database_url.startswith("postgresql") else "database",
    }


@app.get("/api/v1/director/statistics")
def director_statistics(
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    complaints = db.scalars(select(Complaint).order_by(Complaint.created_at)).all()
    citizens = {c.id: c for c in db.scalars(select(Citizen)).all()}
    requests = db.scalars(select(ApprovalRequest).order_by(ApprovalRequest.created_at)).all()

    status_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    region_counts: dict[str, int] = {}
    trend_map: dict[str, dict[str, int]] = {}

    for cmp_obj in complaints:
        status_counts[cmp_obj.status] = status_counts.get(cmp_obj.status, 0) + 1
        category_counts[cmp_obj.category] = category_counts.get(cmp_obj.category, 0) + 1
        cit = citizens.get(cmp_obj.citizen_id) if cmp_obj.citizen_id else None
        reg = cit.region if cit and cit.region else "Boshqa hududlar"
        region_counts[reg] = region_counts.get(reg, 0) + 1
        day = cmp_obj.created_at.strftime("%m-%d") if cmp_obj.created_at else "Noma'lum"
        bucket = trend_map.setdefault(day, {"total": 0, "resolved": 0})
        bucket["total"] += 1
        if cmp_obj.status in ("Hal etildi", "Yopildi"):
            bucket["resolved"] += 1

    approval_activity_map: dict[str, dict[str, int]] = {}
    for req in requests:
        day = req.created_at.strftime("%m-%d") if req.created_at else "Noma'lum"
        b = approval_activity_map.setdefault(day, {"pending": 0, "approved": 0, "rejected": 0})
        if req.approval_status == "PENDING_APPROVAL":
            b["pending"] += 1
        elif req.approval_status == "APPROVED":
            b["approved"] += 1
        elif req.approval_status in ("REJECTED", "RETURNED"):
            b["rejected"] += 1

    return {
        "by_status": [{"name": k, "value": v} for k, v in status_counts.items()],
        "by_category": [{"name": k, "value": v} for k, v in category_counts.items()],
        "by_region": [{"name": k, "value": v} for k, v in region_counts.items()],
        "processing_trends": [{"date": k, "total": v["total"], "resolved": v["resolved"]} for k, v in trend_map.items()],
        "approval_activity": [
            {"date": k, "pending": v["pending"], "approved": v["approved"], "rejected": v["rejected"]}
            for k, v in approval_activity_map.items()
        ],
        "demo_count": sum(1 for x in complaints if x.is_demo),
        "real_count": sum(1 for x in complaints if not x.is_demo),
    }


@app.get("/api/v1/director/activity")
def director_activity(
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    users = db.scalars(select(User)).all()
    requests = db.scalars(select(ApprovalRequest)).all()
    calls = db.scalars(select(Call)).all()
    op = ensure_single_operator(db)
    hist = db.scalars(select(ApprovalHistory).order_by(desc(ApprovalHistory.created_at)).limit(20)).all()
    audits = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(25)).all()

    staff = []
    for u in users:
        if u.role == "REGIONAL_MANAGER":
            submitted = [r for r in requests if r.submitted_by == u.id]
            staff.append(
                {
                    "user_id": u.id,
                    "full_name": u.full_name,
                    "role": u.role,
                    "last_login": u.last_login,
                    "submitted_requests": len(submitted),
                    "approved_requests": sum(1 for r in submitted if r.approval_status == "APPROVED"),
                    "rejected_requests": sum(1 for r in submitted if r.approval_status == "REJECTED"),
                    "pending_requests": sum(1 for r in submitted if r.approval_status == "PENDING_APPROVAL"),
                }
            )
        elif u.role == "OPERATOR":
            handled = [c for c in calls if c.handled_by_user_id == u.id or c.transferred_to_operator]
            completed = [c for c in handled if c.status == "COMPLETED"]
            avg_sec = int(sum(c.duration_seconds for c in completed) / len(completed)) if completed else 0
            staff.append(
                {
                    "user_id": u.id,
                    "full_name": u.full_name,
                    "role": u.role,
                    "last_login": u.last_login,
                    "availability_status": op.availability_status,
                    "extension": op.extension,
                    "handled_calls": len(handled),
                    "completed_calls": len(completed),
                    "avg_handling_seconds": avg_sec,
                }
            )
        elif u.role == "DIRECTOR":
            reviewed = [r for r in requests if r.reviewed_by == u.id]
            staff.append(
                {
                    "user_id": u.id,
                    "full_name": u.full_name,
                    "role": u.role,
                    "last_login": u.last_login,
                    "reviewed_requests": len(reviewed),
                    "approved_count": sum(1 for r in reviewed if r.approval_status == "APPROVED"),
                    "rejected_count": sum(1 for r in reviewed if r.approval_status == "REJECTED"),
                }
            )

    recent_history = []
    for h in hist:
        actor = db.get(User, h.actor_id)
        cmp_obj = db.get(Complaint, h.complaint_id)
        recent_history.append(
            {
                "id": h.id,
                "complaint_id": h.complaint_id,
                "complaint_number": cmp_obj.complaint_number if cmp_obj else "",
                "action": h.action,
                "actor_name": actor.full_name if actor else "",
                "actor_role": actor.role if actor else "",
                "previous_status": h.previous_status,
                "new_status": h.new_status,
                "comment": h.comment,
                "created_at": h.created_at,
            }
        )

    return {
        "staff": staff,
        "recent_approval_history": recent_history,
        "recent_audit_logs": [
            {
                "id": a.id,
                "action": a.action,
                "actor_role": a.actor_role,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "details": a.details,
                "created_at": a.created_at,
            }
            for a in audits
        ],
    }


# ---------------- NOTIFICATIONS ----------------


@app.get("/api/v1/notifications")
def list_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.scalars(
        select(Notification)
        .where(Notification.recipient_user_id == user.id)
        .order_by(desc(Notification.created_at))
        .limit(50)
    ).all()
    unread_count = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.recipient_user_id == user.id,
                Notification.is_read == False,
            )
        )
        or 0
    )
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "description": n.description,
                "notification_type": n.notification_type,
                "related_complaint_id": n.related_complaint_id,
                "related_approval_id": n.related_approval_id,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in rows
        ],
    }


@app.patch("/api/v1/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    n = db.get(Notification, notification_id)
    if not n:
        raise HTTPException(status_code=404, detail="Bildirishnoma topilmadi")
    if n.recipient_user_id != user.id:
        raise HTTPException(status_code=403, detail="Ruxsat yo‘q")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@app.post("/api/v1/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.execute(
        update(Notification)
        .where(Notification.recipient_user_id == user.id, Notification.is_read == False)
        .values(is_read=True)
    )
    db.commit()
    return {"status": "ok"}


# ---------------- CALLS & SINGLE OPERATOR ----------------


@app.get("/api/v1/calls")
def list_calls(
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    stmt = select(Call).order_by(desc(Call.started_at))
    if user.role == "OPERATOR":
        stmt = stmt.where((Call.handled_by_user_id == user.id) | (Call.transferred_to_operator == True))
    rows = db.scalars(stmt).all()
    return [enrich_call(c, db) for c in rows]


@app.get("/api/v1/calls/active")
def active_calls(
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    rows = db.scalars(select(Call).where(Call.ended_at == None).order_by(desc(Call.started_at))).all()
    return [enrich_call(x, db) for x in rows]


@app.get("/api/v1/calls/{call_id}")
def get_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    return enrich_call(c, db)


@app.get("/api/v1/calls/{call_id}/transcription")
def transcription(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    return {"text": c.transcription, "language": c.language}


@app.get("/api/v1/calls/{call_id}/ai-analysis")
def analysis(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR", "OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    return {
        "summary": c.ai_summary,
        "confidence": 0.62 if c.transferred_to_operator else 0.91,
        "demo": settings.app_mode == "demo",
    }


@app.post("/api/v1/calls/{call_id}/handoff")
async def handoff(
    call_id: str,
    payload: HandoffIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    if settings.app_mode != "demo" and not settings.asterisk_ari_url:
        raise HTTPException(status_code=503, detail="Asterisk ARI sozlanmagan; transfer bajarilmadi")

    op = ensure_single_operator(db)
    c.transfer_reason = payload.reason
    c.transferred_to_operator = True

    existing_q = db.scalar(select(QueueEntry).where(QueueEntry.call_id == c.id))
    if not existing_q:
        existing_q = QueueEntry(
            id=str(uuid4()), call_id=c.id, priority=payload.priority, status="WAITING", entered_at=utcnow()
        )
        db.add(existing_q)
    else:
        existing_q.status = "WAITING"
        existing_q.priority = payload.priority

    queued = op.availability_status != "ONLINE" or op.active_call_id is not None
    c.status = "QUEUED" if queued else "TRANSFERRING_TO_OPERATOR"
    db.commit()

    enriched = enrich_call(c, db, existing_q)
    waiting_count = db.scalar(select(func.count(QueueEntry.id)).where(QueueEntry.status == "WAITING")) or 0
    enriched["queued"] = queued
    enriched["waiting_count"] = waiting_count
    enriched["reason"] = payload.reason

    await hub.emit("operator.call.incoming", enriched, target_roles=("OPERATOR",))
    await hub.emit("operator.call.updated", enriched, target_roles=("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR"))
    return {
        "status": c.status,
        "queued": queued,
        "waiting_count": waiting_count,
        "demo": settings.app_mode == "demo",
    }


@app.post("/api/v1/calls/{call_id}/end")
async def end_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    now = utcnow()
    c.status = "COMPLETED"
    c.ended_at = now
    c.is_muted = False
    if c.started_at:
        c.duration_seconds = max(1, int((now - c.started_at).total_seconds()))

    q = db.scalar(select(QueueEntry).where(QueueEntry.call_id == call_id))
    if q and q.status in ("WAITING", "ACCEPTED"):
        q.status = "COMPLETED"

    op = ensure_single_operator(db)
    if op.active_call_id == call_id:
        op.active_call_id = None
        op.availability_status = "ONLINE"
        if op.user_id:
            prof = db.get(OperatorProfile, op.user_id)
            if prof:
                prof.availability_status = "ONLINE"

    write_audit(db, user, "CALL_ENDED", "call", c.id)
    db.commit()

    waiting_entries = db.scalars(
        select(QueueEntry).where(QueueEntry.status == "WAITING").order_by(QueueEntry.entered_at)
    ).all()
    next_call_payload = None
    if waiting_entries and op.availability_status == "ONLINE":
        next_c = db.get(Call, waiting_entries[0].call_id)
        if next_c:
            next_c.status = "TRANSFERRING_TO_OPERATOR"
            db.commit()
            next_call_payload = enrich_call(next_c, db, waiting_entries[0])
            next_call_payload["waiting_count"] = len(waiting_entries)
            await hub.emit("operator.call.incoming", next_call_payload, target_roles=("OPERATOR",))

    await hub.emit(
        "operator.call.updated",
        {"call_id": call_id, "status": "COMPLETED", "waiting_count": len(waiting_entries)},
        target_roles=("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR"),
    )
    return {"status": "COMPLETED", "waiting_count": len(waiting_entries), "next_call": next_call_payload}


@app.get("/api/v1/operator/me")
def operator_me(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    o = ensure_single_operator(db)
    waiting_count = db.scalar(select(func.count(QueueEntry.id)).where(QueueEntry.status == "WAITING")) or 0
    return {
        "id": o.id,
        "user_id": o.user_id,
        "name": o.name,
        "extension": o.extension,
        "status": o.availability_status,
        "active_call_id": o.active_call_id,
        "waiting_count": waiting_count,
        "max_operator_seats": settings.max_operator_seats,
        "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo",
    }


@app.get("/api/v1/operator/status")
def operator_status(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    return operator_me(db=db, user=user)


@app.patch("/api/v1/operator/status")
async def set_operator_status(
    payload: StatusIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    if payload.status not in OPERATOR_STATUSES:
        raise HTTPException(status_code=422, detail="Noto‘g‘ri operator holati")
    o = ensure_single_operator(db, user)
    if o.active_call_id and payload.status in ("ONLINE", "OFFLINE", "BREAK"):
        raise HTTPException(status_code=409, detail="Faol qo‘ng‘iroq yakunlanmaguncha holatni o‘zgartirib bo‘lmaydi")

    o.availability_status = payload.status
    prof = db.get(OperatorProfile, user.id)
    if prof:
        prof.availability_status = payload.status
    write_audit(db, user, "OPERATOR_STATUS_CHANGED", "operator", o.id, payload.status)
    db.commit()

    await hub.emit(
        "operator.call.updated",
        {"operator_status": payload.status},
        target_roles=("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR"),
    )

    if payload.status == "ONLINE" and not o.active_call_id:
        next_q = db.scalar(
            select(QueueEntry).where(QueueEntry.status == "WAITING").order_by(QueueEntry.entered_at)
        )
        if next_q:
            next_c = db.get(Call, next_q.call_id)
            if next_c:
                next_c.status = "TRANSFERRING_TO_OPERATOR"
                db.commit()
                await hub.emit("operator.call.incoming", enrich_call(next_c, db, next_q), target_roles=("OPERATOR",))

    return operator_me(db=db, user=user)


@app.get("/api/v1/operator/dashboard")
def operator_dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    o = ensure_single_operator(db, user)
    today_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    calls = db.scalars(
        select(Call)
        .where((Call.handled_by_user_id == user.id) | (Call.transferred_to_operator == True))
        .order_by(desc(Call.started_at))
    ).all()
    today_completed = [c for c in calls if c.status == "COMPLETED" and c.ended_at and c.ended_at >= today_start]
    completed = [c for c in calls if c.status == "COMPLETED" and c.duration_seconds > 0]
    avg_sec = int(sum(c.duration_seconds for c in completed) / len(completed)) if completed else 0

    waiting = db.scalars(select(QueueEntry).where(QueueEntry.status == "WAITING").order_by(QueueEntry.entered_at)).all()
    active_call = enrich_call(db.get(Call, o.active_call_id), db) if o.active_call_id and db.get(Call, o.active_call_id) else None

    assigned_complaints = [
        complaint_summary_dict(cmp_obj, db)
        for cmp_obj in db.scalars(select(Complaint).order_by(desc(Complaint.created_at))).all()
        if _operator_can_access_complaint(cmp_obj, db)
    ][:8]

    return {
        "operator": operator_me(db=db, user=user),
        "active_call": active_call,
        "waiting_calls_count": len(waiting),
        "today_completed_calls": len(today_completed),
        "transferred_ai_calls": sum(1 for c in calls if c.transferred_to_operator),
        "total_handled_calls": len(completed),
        "avg_handling_seconds": avg_sec,
        "recent_calls": [enrich_call(c, db) for c in calls[:8]],
        "recent_complaints": assigned_complaints,
    }


@app.get("/api/v1/operator/incoming-calls")
def operator_incoming_calls(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    entries = db.scalars(
        select(QueueEntry).where(QueueEntry.status == "WAITING").order_by(QueueEntry.entered_at)
    ).all()
    out = []
    for idx, q in enumerate(entries, start=1):
        c = db.get(Call, q.call_id)
        if c:
            item = enrich_call(c, db, q)
            item["queue_position"] = idx
            out.append(item)
    return out


@app.get("/api/v1/operator/active-call")
def active_operator_call(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    o = ensure_single_operator(db, user)
    if not o.active_call_id:
        return None
    c = db.get(Call, o.active_call_id)
    return enrich_call(c, db) if c else None


@app.get("/api/v1/operator/calls/history")
def operator_call_history(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    rows = db.scalars(
        select(Call)
        .where((Call.handled_by_user_id == user.id) | (Call.transferred_to_operator == True))
        .order_by(desc(Call.started_at))
    ).all()
    return [enrich_call(c, db) for c in rows]


@app.post("/api/v1/operator/calls/{call_id}/accept")
async def accept_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    o = ensure_single_operator(db, user)
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    if o.active_call_id and o.active_call_id != call_id:
        raise HTTPException(status_code=409, detail="Yagona operator band (MAX_OPERATOR_SEATS=1)")

    o.active_call_id = call_id
    o.availability_status = "ON_CALL"
    prof = db.get(OperatorProfile, user.id)
    if prof:
        prof.availability_status = "ON_CALL"
    c.status = "OPERATOR_ON_CALL"
    c.handled_by_user_id = user.id
    if c.complaint_id:
        cmp_obj = db.get(Complaint, c.complaint_id)
        if cmp_obj:
            cmp_obj.assigned_operator_id = o.id
    q = db.scalar(select(QueueEntry).where(QueueEntry.call_id == call_id))
    if q:
        q.status = "ACCEPTED"

    write_audit(db, user, "OPERATOR_CALL_ACCEPTED", "call", c.id)
    db.commit()

    enriched = enrich_call(c, db, q)
    await hub.emit("operator.call.updated", enriched, target_roles=("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR"))
    return {
        "status": "ON_CALL",
        "call": enriched,
        "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo",
    }


@app.post("/api/v1/operator/calls/{call_id}/reject")
async def reject_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    c.status = "CALLBACK_REQUESTED"
    q = db.scalar(select(QueueEntry).where(QueueEntry.call_id == call_id))
    if q:
        q.status = "CALLBACK_REQUESTED"
    write_audit(db, user, "OPERATOR_CALL_REJECTED", "call", c.id)
    db.commit()
    await hub.emit(
        "operator.call.updated",
        {"call_id": call_id, "status": "CALLBACK_REQUESTED"},
        target_roles=("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR"),
    )
    return {"status": "CALLBACK_REQUESTED"}


@app.post("/api/v1/operator/calls/{call_id}/mute")
async def mute_call(
    call_id: str,
    payload: MuteIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    c.is_muted = (not c.is_muted) if (payload is None or payload.muted is None) else payload.muted
    write_audit(db, user, "OPERATOR_CALL_MUTE_TOGGLED", "call", c.id, f"muted={c.is_muted}")
    db.commit()
    await hub.emit(
        "operator.call.updated",
        {"call_id": call_id, "is_muted": c.is_muted, "status": c.status},
        target_roles=("OPERATOR",),
    )
    return {"call_id": call_id, "is_muted": c.is_muted, "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo"}


@app.post("/api/v1/operator/calls/{call_id}/hold")
async def hold_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    c.status = "ON_HOLD"
    write_audit(db, user, "OPERATOR_CALL_HOLD", "call", c.id)
    db.commit()
    await hub.emit("operator.call.updated", {"call_id": call_id, "status": "ON_HOLD"}, target_roles=("OPERATOR",))
    return {"status": "ON_HOLD", "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo"}


@app.post("/api/v1/operator/calls/{call_id}/resume")
async def resume_call(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    c.status = "OPERATOR_ON_CALL"
    write_audit(db, user, "OPERATOR_CALL_RESUMED", "call", c.id)
    db.commit()
    await hub.emit(
        "operator.call.updated",
        {"call_id": call_id, "status": "OPERATOR_ON_CALL"},
        target_roles=("OPERATOR",),
    )
    return {"status": "OPERATOR_ON_CALL", "telephony_mode": "asterisk" if settings.asterisk_ari_url else "demo"}


@app.post("/api/v1/operator/calls/{call_id}/end")
async def operator_end(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    return await end_call(call_id=call_id, db=db, user=user)


@app.post("/api/v1/operator/calls/{call_id}/notes", status_code=201)
async def add_call_note(
    call_id: str,
    payload: OperatorNoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR")),
):
    c = db.get(Call, call_id)
    if not c:
        raise HTTPException(status_code=404, detail="Qo‘ng‘iroq topilmadi")
    if not c.complaint_id:
        raise HTTPException(status_code=400, detail="Qo‘ng‘iroqqa murojaat biriktirilmagan")
    note = ComplaintNote(
        id=str(uuid4()),
        complaint_id=c.complaint_id,
        call_id=c.id,
        author_id=user.id,
        author_role=user.role,
        note_type="OPERATOR_NOTE",
        content=payload.content.strip(),
        created_at=utcnow(),
    )
    db.add(note)
    write_audit(db, user, "OPERATOR_CALL_NOTE_ADDED", "call", c.id, note.content[:120])
    db.commit()
    return {
        "id": note.id,
        "complaint_id": c.complaint_id,
        "call_id": c.id,
        "content": note.content,
        "author_name": user.full_name,
        "author_role": user.role,
        "created_at": note.created_at,
    }


@app.get("/api/v1/call-queue")
def queue(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    return operator_incoming_calls(db=db, user=user)


@app.post("/api/v1/call-queue/{call_id}/callback")
def callback(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER")),
):
    q = db.scalar(select(QueueEntry).where(QueueEntry.call_id == call_id))
    if not q:
        raise HTTPException(status_code=404, detail="Navbat topilmadi")
    q.status = "CALLBACK_REQUESTED"
    db.commit()
    return {"status": q.status}


# ---------------- WEBSOCKET ----------------


@app.websocket("/api/v1/ws")
async def websocket(ws: WebSocket, token: str | None = Query(default=None)):
    user_id = None
    role = None
    if token:
        try:
            payload = decode_token(token, expected_type="access")
            user_id = payload.get("sub")
            role = payload.get("role")
        except HTTPException:
            await ws.close(code=1008)
            return
    await hub.connect(ws, user_id=user_id, role=role)
    try:
        while True:
            await ws.receive_text()
    except Exception:
        hub.disconnect(ws)
