from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session

from .ai_engine import run_two_stage_classification
from .auth import allow, allow_with_query_token
from .config import settings
from .db import get_db
from .dispatch_service import execute_dispatch, get_adapter
from .models import (
    ApprovalHistory,
    ApprovalRequest,
    AuditLog,
    Call,
    Citizen,
    CitizenPersonalData,
    Complaint,
    ComplaintAIAnalysis,
    ComplaintAssignment,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintDispatch,
    ComplaintDocument,
    ComplaintDocumentVersion,
    ComplaintNote,
    ComplaintStatusHistory,
    ComplaintSubcategory,
    District,
    Mahalla,
    Notification,
    Organization,
    OrganizationCategoryAssignment,
    OrganizationDepartment,
    Region,
    RoutingDecision,
    RoutingRule,
    SystemPolicy,
    User,
)
from .pdf_service import generate_complaint_pdf
from .realtime import hub
from .routing_engine import apply_routing_to_complaint, evaluate_routing
from .schemas import (
    AssignOrgIn,
    BulkActionIn,
    CitizenPatchIn,
    ComplaintPatchIn,
    DispatchIn,
    ManagerReviewIn,
    OrganizationIn,
    OrganizationPatchIn,
    PolicyUpdateIn,
    RejectIn,
    RoutingRuleIn,
    RoutingRulePatchIn,
    RoutingTestIn,
    SubmitApprovalReviewIn,
)
from .security import decrypt_passport, encrypt_passport, mask_passport, validate_attachment_file

router = APIRouter(tags=["Directories, Routing, Dispatch"])


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _audit(db: Session, user: User | None, action: str, entity_type: str, entity_id: str, details: str = "") -> None:
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=user.id if user else None,
            actor_role=user.role if user else "SYSTEM",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            created_at=utcnow(),
        )
    )


def create_pdf_version(
    db: Session,
    complaint: Complaint,
    stage: str,
    user: User | None = None,
    include_full_passport: bool = False,
) -> ComplaintDocument:
    latest = db.scalar(
        select(ComplaintDocument)
        .where(ComplaintDocument.complaint_id == complaint.id)
        .order_by(desc(ComplaintDocument.version))
    )
    next_ver = (latest.version + 1) if latest else 1
    doc = ComplaintDocument(
        id=str(uuid4()),
        complaint_id=complaint.id,
        version=next_ver,
        file_name=f"{complaint.complaint_number}_v{next_ver}.pdf",
        generation_status="GENERATING",
    )
    db.add(doc)
    db.flush()

    citizen = db.get(Citizen, complaint.citizen_id) if complaint.citizen_id else None
    pd = db.get(CitizenPersonalData, complaint.citizen_id) if complaint.citizen_id else None
    call_obj = db.get(Call, complaint.call_id) if complaint.call_id else None
    org_obj = db.get(Organization, complaint.primary_organization_id) if complaint.primary_organization_id else None
    attachments = db.scalars(
        select(ComplaintAttachment).where(ComplaintAttachment.complaint_id == complaint.id)
    ).all()
    notes = db.scalars(
        select(ComplaintNote)
        .where(ComplaintNote.complaint_id == complaint.id)
        .order_by(ComplaintNote.created_at)
    ).all()

    passport_display = pd.passport_masked if pd else "NOT_PROVIDED"
    if include_full_passport and user and user.role in ("REGIONAL_MANAGER", "DIRECTOR") and pd and pd.encrypted_passport_number:
        dec = decrypt_passport(pd.encrypted_passport_number)
        if dec:
            passport_display = dec
            _audit(db, user, "PERSONAL_DATA_PASSPORT_PDF", "citizen", citizen.id if citizen else "", complaint.complaint_number)

    path = generate_complaint_pdf(
        complaint,
        citizen,
        call_obj,
        doc,
        notes=notes,
        personal_data=pd,
        organization=org_obj,
        attachments=attachments,
        passport_display=passport_display,
        version_stage=stage,
    )
    doc.storage_path = str(path)
    doc.file_size = path.stat().st_size
    doc.generation_status = "READY"
    db.add(
        ComplaintDocumentVersion(
            id=str(uuid4()),
            complaint_id=complaint.id,
            document_id=doc.id,
            version=next_ver,
            version_stage=stage,
            file_name=doc.file_name,
            storage_path=doc.storage_path,
            file_size=doc.file_size,
            created_by=user.id if user else None,
            includes_full_passport=include_full_passport,
        )
    )
    return doc


# ---------------- CATEGORIES ----------------


@router.get("/api/v1/categories")
def list_categories(
    include_inactive: bool = Query(default=False),
    q: str = Query(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    stmt = select(ComplaintCategory).order_by(ComplaintCategory.sort_order)
    if not include_inactive:
        stmt = stmt.where(ComplaintCategory.is_active == True)
    cats = db.scalars(stmt).all()
    needle = q.strip().lower()
    out = []
    for c in cats:
        subs = db.scalars(
            select(ComplaintSubcategory)
            .where(ComplaintSubcategory.category_id == c.id)
            .order_by(ComplaintSubcategory.sort_order)
        ).all()
        if not include_inactive:
            subs = [s for s in subs if s.is_active]
        if needle:
            cat_match = needle in f"{c.code} {c.name_uz} {c.name_ru}".lower()
            matching_subs = [s for s in subs if needle in f"{s.code} {s.name_uz} {s.name_ru}".lower()]
            if not cat_match and not matching_subs:
                continue
            if not cat_match:
                subs = matching_subs
        out.append(
            {
                "id": c.id,
                "code": c.code,
                "name_uz": c.name_uz,
                "name_ru": c.name_ru,
                "description": c.description,
                "is_active": c.is_active,
                "subcategories": [
                    {
                        "id": s.id,
                        "category_id": s.category_id,
                        "code": s.code,
                        "name_uz": s.name_uz,
                        "name_ru": s.name_ru,
                        "description": s.description,
                        "is_active": s.is_active,
                    }
                    for s in subs
                ],
            }
        )
    return out


@router.get("/api/v1/categories/{category_id}/subcategories")
def list_subcategories(
    category_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    cat = db.get(ComplaintCategory, category_id)
    if not cat:
        raise HTTPException(404, "Kategoriya topilmadi")
    subs = db.scalars(
        select(ComplaintSubcategory)
        .where(ComplaintSubcategory.category_id == category_id, ComplaintSubcategory.is_active == True)
        .order_by(ComplaintSubcategory.sort_order)
    ).all()
    return [
        {
            "id": s.id,
            "category_id": s.category_id,
            "code": s.code,
            "name_uz": s.name_uz,
            "name_ru": s.name_ru,
            "description": s.description,
            "is_active": s.is_active,
        }
        for s in subs
    ]


# ---------------- GEOGRAPHY ----------------


@router.get("/api/v1/geography/regions")
def list_regions(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    rows = db.scalars(select(Region).where(Region.is_active == True).order_by(Region.sort_order)).all()
    return [{"id": r.id, "code": r.code, "name_uz": r.name_uz, "name_ru": r.name_ru} for r in rows]


@router.get("/api/v1/geography/regions/{region_id}/districts")
def list_districts(
    region_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    reg = db.get(Region, region_id)
    if not reg:
        raise HTTPException(404, "Hudud topilmadi")
    rows = db.scalars(
        select(District).where(District.region_id == region_id, District.is_active == True).order_by(District.name_uz)
    ).all()
    return [
        {
            "id": d.id,
            "region_id": d.region_id,
            "code": d.code,
            "name_uz": d.name_uz,
            "name_ru": d.name_ru,
            "district_type": d.district_type,
        }
        for d in rows
    ]


@router.get("/api/v1/geography/districts/{district_id}/mahallas")
def list_mahallas(
    district_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    dist = db.get(District, district_id)
    if not dist:
        raise HTTPException(404, "Tuman topilmadi")
    rows = db.scalars(
        select(Mahalla).where(Mahalla.district_id == district_id, Mahalla.is_active == True).order_by(Mahalla.name_uz)
    ).all()
    return [{"id": m.id, "district_id": m.district_id, "code": m.code, "name_uz": m.name_uz} for m in rows]


# ---------------- CITIZENS & PROTECTED PERSONAL DATA ----------------


@router.get("/api/v1/citizens/{citizen_id}")
def get_citizen_detail(
    citizen_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise HTTPException(404, "Fuqaro topilmadi")
    pd = db.get(CitizenPersonalData, c.id)
    return {
        "id": c.id,
        "full_name": c.full_name,
        "first_name": c.first_name or (pd.first_name if pd else ""),
        "last_name": c.last_name or (pd.last_name if pd else ""),
        "middle_name": c.middle_name or (pd.middle_name if pd else ""),
        "phone": c.phone,
        "passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
        "has_passport": bool(pd and pd.encrypted_passport_number),
        "gender": pd.gender if pd else "Ko'rsatilmagan",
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
    }


@router.patch("/api/v1/citizens/{citizen_id}")
def patch_citizen(
    citizen_id: str,
    payload: CitizenPatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise HTTPException(404, "Fuqaro topilmadi")
    pd = db.get(CitizenPersonalData, c.id)
    if not pd:
        pd = CitizenPersonalData(citizen_id=c.id)
        db.add(pd)

    if payload.first_name is not None:
        c.first_name = payload.first_name.strip()
        pd.first_name = c.first_name
    if payload.last_name is not None:
        c.last_name = payload.last_name.strip()
        pd.last_name = c.last_name
    if payload.middle_name is not None:
        c.middle_name = payload.middle_name.strip()
        pd.middle_name = c.middle_name
    if payload.first_name is not None or payload.last_name is not None:
        c.full_name = " ".join(p for p in (c.first_name, c.last_name) if p and p != "NOT_PROVIDED").strip() or c.full_name

    if payload.passport_number is not None:
        raw_p = payload.passport_number.strip()
        if raw_p:
            pd.encrypted_passport_number = encrypt_passport(raw_p)
            pd.passport_masked = mask_passport(raw_p)
    if payload.gender is not None:
        pd.gender = payload.gender
    if payload.birth_year is not None:
        pd.birth_year = payload.birth_year
    if payload.employment_status is not None:
        pd.employment_status = payload.employment_status
    if payload.region_id is not None:
        reg = db.get(Region, payload.region_id)
        if not reg:
            raise HTTPException(422, "Noto‘g‘ri viloyat")
        c.region_id = reg.id
        c.region = reg.name_uz
        pd.region_id = reg.id
    if payload.district_id is not None:
        dist = db.get(District, payload.district_id)
        if not dist:
            raise HTTPException(422, "Noto‘g‘ri tuman")
        c.district_id = dist.id
        c.district = dist.name_uz
        pd.district_id = dist.id
    if payload.mahalla_id is not None:
        mah = db.get(Mahalla, payload.mahalla_id)
        if mah:
            c.mahalla_id = mah.id
            c.mahalla = mah.name_uz
            pd.mahalla_id = mah.id
    if payload.address is not None:
        c.address = payload.address.strip()
        pd.address = c.address
    if payload.email is not None:
        c.email = payload.email.strip()

    _audit(db, user, "CITIZEN_UPDATED", "citizen", c.id)
    db.commit()
    return get_citizen_detail(citizen_id=c.id, db=db, user=user)


@router.get("/api/v1/citizens/{citizen_id}/passport")
def get_citizen_full_passport(
    citizen_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Citizen, citizen_id)
    if not c:
        raise HTTPException(404, "Fuqaro topilmadi")
    pd = db.get(CitizenPersonalData, c.id)
    full_val = decrypt_passport(pd.encrypted_passport_number) if pd and pd.encrypted_passport_number else ""
    _audit(db, user, "PERSONAL_DATA_PASSPORT_ACCESSED", "citizen", c.id, f"by={user.username}")
    db.commit()
    return {
        "citizen_id": c.id,
        "passport_number": full_val or "NOT_PROVIDED",
        "passport_masked": pd.passport_masked if pd else "NOT_PROVIDED",
    }


# ---------------- ORGANIZATIONS & ROUTING RULES ----------------


def _serialize_org(o: Organization, db: Session) -> dict:
    reg = db.get(Region, o.region_id) if o.region_id else None
    dist = db.get(District, o.district_id) if o.district_id else None
    cat_assigns = db.scalars(
        select(OrganizationCategoryAssignment).where(OrganizationCategoryAssignment.organization_id == o.id)
    ).all()
    cat_ids = list({a.category_id for a in cat_assigns})
    depts = db.scalars(select(OrganizationDepartment).where(OrganizationDepartment.organization_id == o.id)).all()
    return {
        "id": o.id,
        "code": o.code,
        "official_name": o.official_name,
        "short_name": o.short_name,
        "org_type": o.org_type,
        "parent_organization_id": o.parent_organization_id,
        "region_id": o.region_id,
        "region_name": reg.name_uz if reg else "Respublika bo‘yicha",
        "district_id": o.district_id,
        "district_name": dist.name_uz if dist else "",
        "address": o.address,
        "phone": o.phone,
        "email": o.email,
        "responsible_department": o.responsible_department,
        "responsible_staff": o.responsible_staff,
        "is_active": o.is_active,
        "is_demo": o.is_demo,
        "integration_type": o.integration_type,
        "category_ids": cat_ids,
        "departments": [{"id": d.id, "name": d.name, "head_name": d.head_name, "phone": d.phone} for d in depts],
    }


@router.get("/api/v1/organizations")
@router.get("/api/v1/routing/organizations")
def list_organizations(
    active_only: bool = Query(default=False),
    region_id: str | None = Query(default=None),
    q: str = Query(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    stmt = select(Organization).order_by(Organization.official_name)
    if active_only:
        stmt = stmt.where(Organization.is_active == True)
    if region_id:
        stmt = stmt.where((Organization.region_id == region_id) | (Organization.region_id == None))
    rows = db.scalars(stmt).all()
    out = [_serialize_org(o, db) for o in rows]
    if q.strip():
        needle = q.strip().lower()
        out = [x for x in out if needle in f"{x['official_name']} {x['short_name']} {x['org_type']} {x['region_name']}".lower()]
    return out


@router.post("/api/v1/organizations", status_code=201)
def create_organization(
    payload: OrganizationIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    if db.scalar(select(Organization).where(Organization.code == payload.code.strip())):
        raise HTTPException(409, "Bu kodli tashkilot allaqachon mavjud")
    o = Organization(
        id=str(uuid4()),
        code=payload.code.strip().upper(),
        official_name=payload.official_name.strip(),
        short_name=payload.short_name.strip(),
        org_type=payload.org_type,
        parent_organization_id=payload.parent_organization_id,
        region_id=payload.region_id,
        district_id=payload.district_id,
        address=payload.address,
        phone=payload.phone,
        email=payload.email,
        responsible_department=payload.responsible_department,
        responsible_staff=payload.responsible_staff,
        is_active=payload.is_active,
        is_demo=payload.is_demo,
    )
    db.add(o)
    db.flush()
    for cid in payload.category_ids:
        if db.get(ComplaintCategory, cid):
            db.add(OrganizationCategoryAssignment(id=str(uuid4()), organization_id=o.id, category_id=cid))
    _audit(db, user, "ORGANIZATION_CREATED", "organization", o.id, o.code)
    db.commit()
    return _serialize_org(o, db)


@router.patch("/api/v1/organizations/{org_id}")
def update_organization(
    org_id: str,
    payload: OrganizationPatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    o = db.get(Organization, org_id)
    if not o:
        raise HTTPException(404, "Tashkilot topilmadi")
    for field in (
        "official_name",
        "short_name",
        "org_type",
        "region_id",
        "district_id",
        "address",
        "phone",
        "email",
        "responsible_department",
        "responsible_staff",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(o, field, val)
    _audit(db, user, "ORGANIZATION_UPDATED", "organization", o.id, f"active={o.is_active}")
    db.commit()
    return _serialize_org(o, db)


def _serialize_rule(r: RoutingRule, db: Session) -> dict:
    cat = db.get(ComplaintCategory, r.category_id) if r.category_id else None
    sub = db.get(ComplaintSubcategory, r.subcategory_id) if r.subcategory_id else None
    reg = db.get(Region, r.region_id) if r.region_id else None
    dist = db.get(District, r.district_id) if r.district_id else None
    porg = db.get(Organization, r.primary_organization_id)
    forg = db.get(Organization, r.fallback_organization_id) if r.fallback_organization_id else None
    return {
        "id": r.id,
        "name": r.name,
        "category_id": r.category_id,
        "category_name": cat.name_uz if cat else "Barcha kategoriyalar",
        "subcategory_id": r.subcategory_id,
        "subcategory_name": sub.name_uz if sub else "Barcha subkategoriyalar",
        "region_id": r.region_id,
        "region_name": reg.name_uz if reg else "Barcha hududlar",
        "district_id": r.district_id,
        "district_name": dist.name_uz if dist else "Barcha tumanlar",
        "primary_organization_id": r.primary_organization_id,
        "primary_organization_name": porg.official_name if porg else "",
        "secondary_organization_ids": json.loads(r.secondary_organization_ids or "[]"),
        "fallback_organization_id": r.fallback_organization_id,
        "fallback_organization_name": forg.short_name if forg else "",
        "priority_order": r.priority_order,
        "is_active": r.is_active,
        "notes": r.notes,
    }


@router.get("/api/v1/routing/rules")
def list_routing_rules(
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR", "REGIONAL_MANAGER")),
):
    rows = db.scalars(select(RoutingRule).order_by(RoutingRule.priority_order)).all()
    return [_serialize_rule(r, db) for r in rows]


@router.post("/api/v1/routing/rules", status_code=201)
def create_routing_rule(
    payload: RoutingRuleIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    org = db.get(Organization, payload.primary_organization_id)
    if not org or not org.is_active:
        raise HTTPException(422, "Faol asosiy tashkilot tanlanishi shart")
    r = RoutingRule(
        id=str(uuid4()),
        name=payload.name.strip(),
        category_id=payload.category_id or None,
        subcategory_id=payload.subcategory_id or None,
        region_id=payload.region_id or None,
        district_id=payload.district_id or None,
        primary_organization_id=payload.primary_organization_id,
        secondary_organization_ids=json.dumps(payload.secondary_organization_ids),
        fallback_organization_id=payload.fallback_organization_id or None,
        priority_order=payload.priority_order,
        is_active=payload.is_active,
        notes=payload.notes,
    )
    db.add(r)
    _audit(db, user, "ROUTING_RULE_CREATED", "routing_rule", r.id, r.name)
    db.commit()
    return _serialize_rule(r, db)


@router.patch("/api/v1/routing/rules/{rule_id}")
def update_routing_rule(
    rule_id: str,
    payload: RoutingRulePatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    r = db.get(RoutingRule, rule_id)
    if not r:
        raise HTTPException(404, "Yo‘naltirish qoidasi topilmadi")
    for field in (
        "name",
        "category_id",
        "subcategory_id",
        "region_id",
        "district_id",
        "primary_organization_id",
        "fallback_organization_id",
        "priority_order",
        "is_active",
        "notes",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(r, field, val if val != "" else None)
    if payload.secondary_organization_ids is not None:
        r.secondary_organization_ids = json.dumps(payload.secondary_organization_ids)
    _audit(db, user, "ROUTING_RULE_UPDATED", "routing_rule", r.id, f"active={r.is_active}")
    db.commit()
    return _serialize_rule(r, db)


@router.post("/api/v1/routing/test")
def test_routing(
    payload: RoutingTestIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR", "REGIONAL_MANAGER")),
):
    return evaluate_routing(
        db,
        category_id=payload.category_id,
        subcategory_id=payload.subcategory_id,
        region_id=payload.region_id,
        district_id=payload.district_id,
    )


# ---------------- COMPLAINT CLASSIFICATION, ROUTING, ATTACHMENTS, HISTORY ----------------


@router.patch("/api/v1/complaints/{complaint_id}")
async def patch_complaint(
    complaint_id: str,
    payload: ComplaintPatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    if payload.title is not None:
        c.title = payload.title.strip()
    if payload.description is not None and not c.original_complaint_text:
        c.original_complaint_text = c.description
    if payload.description is not None:
        c.description = payload.description.strip()
    if payload.manager_edited_text is not None:
        c.manager_edited_text = payload.manager_edited_text.strip()
    if payload.manager_formal_text is not None:
        c.manager_formal_text = payload.manager_formal_text.strip()
    if payload.category_id is not None:
        cat = db.get(ComplaintCategory, payload.category_id)
        if cat:
            c.category_id = cat.id
            c.category = cat.name_uz
    if payload.subcategory_id is not None:
        sub = db.get(ComplaintSubcategory, payload.subcategory_id)
        if sub:
            c.subcategory_id = sub.id
            c.subcategory = sub.name_uz
            if not payload.category_id:
                cat = db.get(ComplaintCategory, sub.category_id)
                if cat:
                    c.category_id = cat.id
                    c.category = cat.name_uz
    if payload.region_id is not None:
        c.region_id = payload.region_id
    if payload.district_id is not None:
        c.district_id = payload.district_id
    if payload.mahalla_id is not None:
        c.mahalla_id = payload.mahalla_id
    for field in ("priority", "incident_date", "incident_location", "target_entity_name", "payment_amount", "requested_resolution", "additional_info", "is_draft"):
        val = getattr(payload, field)
        if val is not None:
            setattr(c, field, val)
    c.updated_at = utcnow()
    _audit(db, user, "COMPLAINT_UPDATED", "complaint", c.id)
    db.commit()
    return {"id": c.id, "complaint_number": c.complaint_number, "status": c.status, "updated_at": c.updated_at}


@router.get("/api/v1/complaints/{complaint_id}/history")
def get_complaint_history(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    status_rows = db.scalars(
        select(ComplaintStatusHistory).where(ComplaintStatusHistory.complaint_id == c.id).order_by(desc(ComplaintStatusHistory.created_at))
    ).all()
    routing_rows = db.scalars(
        select(RoutingDecision).where(RoutingDecision.complaint_id == c.id).order_by(desc(RoutingDecision.created_at))
    ).all()
    approval_rows = db.scalars(
        select(ApprovalHistory).where(ApprovalHistory.complaint_id == c.id).order_by(desc(ApprovalHistory.created_at))
    ).all()
    return {
        "complaint_id": c.id,
        "status_history": [
            {
                "id": h.id,
                "previous_status": h.previous_status,
                "new_status": h.new_status,
                "actor_role": h.actor_role,
                "reason": h.reason,
                "created_at": h.created_at,
            }
            for h in status_rows
        ],
        "routing_history": [
            {
                "id": r.id,
                "primary_organization_id": r.primary_organization_id,
                "assignment_method": r.assignment_method,
                "routing_status": r.routing_status,
                "confidence": r.confidence,
                "explanation": r.explanation,
                "created_at": r.created_at,
            }
            for r in routing_rows
        ],
        "approval_history": [
            {
                "id": a.id,
                "action": a.action,
                "previous_status": a.previous_status,
                "new_status": a.new_status,
                "comment": a.comment,
                "created_at": a.created_at,
            }
            for a in approval_rows
        ],
    }


@router.get("/api/v1/complaints/{complaint_id}/routing")
def get_complaint_routing(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    decisions = db.scalars(
        select(RoutingDecision).where(RoutingDecision.complaint_id == c.id).order_by(desc(RoutingDecision.created_at))
    ).all()
    primary_org = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    sec_ids = json.loads(c.secondary_organization_ids or "[]")
    sec_orgs = [db.get(Organization, sid) for sid in sec_ids]
    return {
        "complaint_id": c.id,
        "routing_status": c.routing_status,
        "assignment_status": c.assignment_status,
        "primary_organization": _serialize_org(primary_org, db) if primary_org else None,
        "secondary_organizations": [_serialize_org(o, db) for o in sec_orgs if o],
        "responsible_department": c.responsible_department,
        "decisions": [
            {
                "id": d.id,
                "assignment_method": d.assignment_method,
                "routing_status": d.routing_status,
                "confidence": d.confidence,
                "explanation": d.explanation,
                "created_at": d.created_at,
            }
            for d in decisions
        ],
    }


@router.post("/api/v1/complaints/{complaint_id}/classify")
async def classify_complaint_endpoint(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    call_obj = db.get(Call, c.call_id) if c.call_id else None
    ai_res = run_two_stage_classification(
        db,
        complaint_text=c.original_complaint_text or c.description,
        transcript=call_obj.transcription if call_obj else "",
        address_text=c.original_address_text,
        explicit_region_id=c.region_id,
        explicit_district_id=c.district_id,
    )
    val = ai_res["validated"]
    c.category_id = val["category_id"]
    c.subcategory_id = val["subcategory_id"]
    c.category = val["category"]
    c.subcategory = val["subcategory"]
    c.priority = val["priority"]
    c.sentiment = val["sentiment"]
    c.ai_summary = val["summary"]
    c.classification_status = "NEEDS_MANUAL_CLASSIFICATION" if val["needs_manual_classification"] else "AI_CLASSIFIED"
    if val["needs_manual_classification"]:
        c.status = "Qo'lda tekshirish kerak"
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
    _audit(db, user, "COMPLAINT_AI_CLASSIFIED", "complaint", c.id, f"conf={val['confidence']}")
    db.commit()
    await hub.emit("complaint.ai.classified", {"complaint_id": c.id, "confidence": val["confidence"]})
    return val


@router.post("/api/v1/complaints/{complaint_id}/route")
async def route_complaint_endpoint(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    routing_res = evaluate_routing(
        db,
        category_id=c.category_id,
        subcategory_id=c.subcategory_id,
        region_id=c.region_id,
        district_id=c.district_id,
    )
    apply_routing_to_complaint(db, c, routing_res, actor_id=user.id, method="RULE_ENGINE")
    if routing_res["routing_status"] == "NEEDS_ORGANIZATION_REVIEW":
        c.status = "Tashkilot belgilanmagan"
    _audit(db, user, "COMPLAINT_ROUTED", "complaint", c.id, routing_res["routing_status"])
    db.commit()
    await hub.emit("complaint.routed", {"complaint_id": c.id, "routing_status": routing_res["routing_status"]})
    return routing_res


@router.post("/api/v1/complaints/{complaint_id}/assign")
async def assign_complaint_org(
    complaint_id: str,
    payload: AssignOrgIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    if not payload.primary_organization_id:
        raise HTTPException(422, "Asosiy tashkilot ID majburiy")
    org = db.get(Organization, payload.primary_organization_id)
    if not org or not org.is_active:
        raise HTTPException(422, "Faol tashkilot topilmadi")

    c.primary_organization_id = org.id
    c.secondary_organization_ids = json.dumps(payload.secondary_organization_ids)
    c.responsible_department = payload.responsible_department or org.responsible_department
    c.assignment_status = "MANUALLY_CHANGED"
    c.routing_status = "MANUALLY_OVERRIDDEN"

    db.add(
        RoutingDecision(
            id=str(uuid4()),
            complaint_id=c.id,
            primary_organization_id=org.id,
            secondary_organization_ids=c.secondary_organization_ids,
            assignment_method="MANAGER_OVERRIDE",
            routing_status="MANUALLY_OVERRIDDEN",
            confidence=1.0,
            explanation=payload.reason or f"{user.full_name} tomonidan '{org.short_name}' tashkilotiga yo‘naltirildi.",
            decided_by=user.id,
        )
    )
    db.add(
        ComplaintAssignment(
            id=str(uuid4()),
            complaint_id=c.id,
            organization_id=org.id,
            role_type="PRIMARY",
            assigned_by=user.id,
            method="MANAGER_OVERRIDE",
        )
    )
    _audit(db, user, "COMPLAINT_ASSIGNED_MANUALLY", "complaint", c.id, org.code)
    db.commit()
    await hub.emit("complaint.assigned", {"complaint_id": c.id, "organization_id": org.id})
    return get_complaint_routing(complaint_id=c.id, db=db, user=user)


# ---------------- ATTACHMENTS & DOCUMENTS ----------------


@router.post("/api/v1/complaints/{complaint_id}/attachments", status_code=201)
async def upload_attachment(
    complaint_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    content = await file.read()
    ok, err = validate_attachment_file(file.filename or "file", file.content_type, len(content))
    if not ok:
        raise HTTPException(422, err)

    safe_name = Path(file.filename or "attachment").name
    stored_name = f"{c.complaint_number}_{uuid4().hex[:8]}_{safe_name}"
    dest = settings.attachments_dir / stored_name
    dest.write_bytes(content)

    att = ComplaintAttachment(
        id=str(uuid4()),
        complaint_id=c.id,
        file_name=safe_name,
        stored_name=stored_name,
        storage_path=str(dest),
        mime_type=file.content_type or "application/octet-stream",
        file_size=len(content),
        uploaded_by=user.id,
        scan_status="CLEAN_LOCAL_CHECK",
    )
    db.add(att)
    _audit(db, user, "ATTACHMENT_UPLOADED", "complaint", c.id, f"{safe_name} ({len(content)} bytes)")
    db.commit()
    return {
        "id": att.id,
        "complaint_id": c.id,
        "file_name": att.file_name,
        "mime_type": att.mime_type,
        "file_size": att.file_size,
        "uploaded_by": user.full_name,
        "created_at": att.created_at,
    }


@router.get("/api/v1/complaints/{complaint_id}/attachments/{att_id}/download")
def download_attachment(
    complaint_id: str,
    att_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow_with_query_token("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    att = db.get(ComplaintAttachment, att_id)
    if not att or att.complaint_id != complaint_id or not Path(att.storage_path).exists():
        raise HTTPException(404, "Fayl topilmadi")
    _audit(db, user, "ATTACHMENT_DOWNLOADED", "complaint", complaint_id, att.file_name)
    db.commit()
    return FileResponse(att.storage_path, media_type=att.mime_type, filename=att.file_name)


@router.delete("/api/v1/complaints/{complaint_id}/attachments/{att_id}")
def delete_attachment(
    complaint_id: str,
    att_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR")),
):
    att = db.get(ComplaintAttachment, att_id)
    if not att or att.complaint_id != complaint_id:
        raise HTTPException(404, "Ilova topilmadi")
    try:
        Path(att.storage_path).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(att)
    _audit(db, user, "ATTACHMENT_DELETED", "complaint", complaint_id, att.file_name)
    db.commit()
    return {"status": "deleted"}


@router.get("/api/v1/complaints/{complaint_id}/documents")
def list_complaint_documents(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    versions = db.scalars(
        select(ComplaintDocumentVersion)
        .where(ComplaintDocumentVersion.complaint_id == c.id)
        .order_by(desc(ComplaintDocumentVersion.version))
    ).all()
    attachments = db.scalars(
        select(ComplaintAttachment).where(ComplaintAttachment.complaint_id == c.id).order_by(desc(ComplaintAttachment.created_at))
    ).all()
    return {
        "complaint_id": c.id,
        "pdf_versions": [
            {
                "id": v.id,
                "document_id": v.document_id,
                "version": v.version,
                "version_stage": v.version_stage,
                "file_name": v.file_name,
                "file_size": v.file_size,
                "created_at": v.created_at,
                "url": f"/api/v1/complaints/{c.id}/pdf?version={v.version}",
            }
            for v in versions
        ],
        "attachments": [
            {
                "id": a.id,
                "file_name": a.file_name,
                "mime_type": a.mime_type,
                "file_size": a.file_size,
                "scan_status": a.scan_status,
                "created_at": a.created_at,
                "download_url": f"/api/v1/complaints/{c.id}/attachments/{a.id}/download",
            }
            for a in attachments
        ],
    }


@router.post("/api/v1/complaints/bulk")
async def bulk_complaint_action(
    payload: BulkActionIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER", "DIRECTOR")),
):
    processed = 0
    for cid in payload.complaint_ids:
        c = db.get(Complaint, cid)
        if not c:
            continue
        if payload.action == "generate_pdf":
            create_pdf_version(db, c, stage="MANAGER_REVIEWED", user=user)
            processed += 1
        elif payload.action == "assign_organization" and payload.organization_id:
            org = db.get(Organization, payload.organization_id)
            if org and org.is_active:
                c.primary_organization_id = org.id
                c.assignment_status = "MANUALLY_CHANGED"
                c.routing_status = "MANUALLY_OVERRIDDEN"
                processed += 1
    _audit(db, user, f"BULK_{payload.action.upper()}", "complaint", ",".join(payload.complaint_ids[:5]))
    db.commit()
    return {"processed": processed}


# ---------------- MANAGER REVIEW & SUBMIT FOR APPROVAL ----------------


def _apply_manager_review(db: Session, c: Complaint, payload: ManagerReviewIn, user: User) -> None:
    cit = db.get(Citizen, c.citizen_id) if c.citizen_id else None
    pd = db.get(CitizenPersonalData, c.citizen_id) if c.citizen_id else None
    if cit and pd:
        if payload.first_name is not None:
            cit.first_name = payload.first_name.strip()
            pd.first_name = cit.first_name
        if payload.last_name is not None:
            cit.last_name = payload.last_name.strip()
            pd.last_name = cit.last_name
        if payload.first_name is not None or payload.last_name is not None:
            cit.full_name = " ".join(p for p in (cit.first_name, cit.last_name) if p and p != "NOT_PROVIDED").strip() or cit.full_name
        if payload.passport_number is not None and payload.passport_number.strip():
            pd.encrypted_passport_number = encrypt_passport(payload.passport_number)
            pd.passport_masked = mask_passport(payload.passport_number)
        if payload.gender is not None:
            pd.gender = payload.gender
        if payload.birth_year is not None:
            pd.birth_year = payload.birth_year
        if payload.employment_status is not None:
            pd.employment_status = payload.employment_status
        if payload.address is not None:
            cit.address = payload.address.strip()
            pd.address = cit.address

    if payload.region_id is not None:
        reg = db.get(Region, payload.region_id)
        if not reg:
            raise HTTPException(422, "Noto‘g‘ri viloyat")
        c.region_id = reg.id
        if cit:
            cit.region_id = reg.id
            cit.region = reg.name_uz
    if payload.district_id is not None:
        dist = db.get(District, payload.district_id)
        if not dist:
            raise HTTPException(422, "Noto‘g‘ri tuman")
        c.district_id = dist.id
        if cit:
            cit.district_id = dist.id
            cit.district = dist.name_uz
    if payload.mahalla_id is not None:
        mah = db.get(Mahalla, payload.mahalla_id)
        if mah:
            c.mahalla_id = mah.id
            if cit:
                cit.mahalla_id = mah.id
                cit.mahalla = mah.name_uz

    if payload.category_id is not None:
        cat = db.get(ComplaintCategory, payload.category_id)
        if cat:
            c.category_id = cat.id
            c.category = cat.name_uz
            c.classification_status = "MANUALLY_VERIFIED"
    if payload.subcategory_id is not None:
        sub = db.get(ComplaintSubcategory, payload.subcategory_id)
        if sub:
            c.subcategory_id = sub.id
            c.subcategory = sub.name_uz
            cat = db.get(ComplaintCategory, sub.category_id)
            if cat:
                c.category_id = cat.id
                c.category = cat.name_uz
            c.classification_status = "MANUALLY_VERIFIED"

    if payload.primary_organization_id is not None:
        org = db.get(Organization, payload.primary_organization_id)
        if not org or not org.is_active:
            raise HTTPException(422, "Faol tashkilot tanlang")
        c.primary_organization_id = org.id
        c.responsible_department = org.responsible_department
        c.assignment_status = "MANUALLY_CHANGED"
        c.routing_status = "MANUALLY_OVERRIDDEN"
        db.add(
            RoutingDecision(
                id=str(uuid4()),
                complaint_id=c.id,
                primary_organization_id=org.id,
                secondary_organization_ids=json.dumps(payload.secondary_organization_ids or []),
                assignment_method="MANAGER_OVERRIDE",
                routing_status="MANUALLY_OVERRIDDEN",
                confidence=1.0,
                explanation=f"Hududiy menejer {user.full_name} tomonidan tanlandi.",
                decided_by=user.id,
            )
        )
    if payload.secondary_organization_ids is not None:
        c.secondary_organization_ids = json.dumps(payload.secondary_organization_ids)
    if payload.priority is not None:
        c.priority = payload.priority
    if payload.manager_edited_text is not None:
        c.manager_edited_text = payload.manager_edited_text.strip()
    if payload.manager_formal_text is not None:
        c.manager_formal_text = payload.manager_formal_text.strip()
    if payload.internal_note and payload.internal_note.strip():
        db.add(
            ComplaintNote(
                id=str(uuid4()),
                complaint_id=c.id,
                author_id=user.id,
                author_role=user.role,
                note_type="MANAGER_NOTE",
                content=payload.internal_note.strip(),
                created_at=utcnow(),
            )
        )
    c.is_draft = False
    c.updated_at = utcnow()


@router.post("/api/v1/manager/complaints/{complaint_id}/review")
async def manager_review_complaint(
    complaint_id: str,
    payload: ManagerReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    _apply_manager_review(db, c, payload, user)
    if c.status in ("Yangi", "AI tomonidan qabul qilindi", "Qo'lda tekshirish kerak", "Tashkilot belgilanmagan"):
        prev = c.status
        c.status = "Menedjer ko'rib chiqmoqda"
        db.add(
            ComplaintStatusHistory(
                id=str(uuid4()),
                complaint_id=c.id,
                previous_status=prev,
                new_status=c.status,
                actor_id=user.id,
                actor_role=user.role,
                reason="Menejer tomonidan ko‘rib chiqildi va tahrirlandi",
            )
        )
    doc = create_pdf_version(db, c, stage="MANAGER_REVIEWED", user=user) if payload.regenerate_pdf else None
    _audit(db, user, "MANAGER_COMPLAINT_REVIEWED", "complaint", c.id)
    db.commit()
    await hub.emit("complaint.manager_reviewed", {"complaint_id": c.id, "version": doc.version if doc else None})
    if doc:
        await hub.emit("complaint.pdf.ready", {"complaint_id": c.id, "version": doc.version})
    return {
        "complaint_id": c.id,
        "status": c.status,
        "pdf_version": doc.version if doc else None,
        "routing_status": c.routing_status,
        "primary_organization_id": c.primary_organization_id,
    }


@router.post("/api/v1/manager/complaints/{complaint_id}/submit-approval", status_code=201)
async def manager_submit_approval(
    complaint_id: str,
    payload: SubmitApprovalReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("REGIONAL_MANAGER")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")

    existing_pending = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.complaint_id == c.id,
            ApprovalRequest.approval_status == "PENDING_APPROVAL",
        )
    )
    if existing_pending:
        raise HTTPException(409, "Ushbu murojaat bo‘yicha rahbar tasdig‘ida turgan so‘rov allaqachon mavjud")

    _apply_manager_review(db, c, payload, user)
    if not c.primary_organization_id:
        raise HTTPException(422, "Tasdiqlashga yuborishdan oldin mas’ul tashkilotni tanlang")

    doc = create_pdf_version(db, c, stage="MANAGER_REVIEWED", user=user)
    now = utcnow()
    req = ApprovalRequest(
        id=str(uuid4()),
        complaint_id=c.id,
        submitted_by=user.id,
        current_status=c.status,
        proposed_status=payload.proposed_status or "Tasdiqlandi",
        manager_note=payload.manager_note.strip(),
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
            new_status=req.proposed_status,
            comment=req.manager_note,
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
                description=f"{c.complaint_number} bo‘yicha tayyorlangan murojaat tasdiqlash uchun yuborildi.",
                notification_type="complaint.approval.submitted",
                related_complaint_id=c.id,
                related_approval_id=req.id,
                is_read=False,
                created_at=now,
            )
        )
    _audit(db, user, "MANAGER_SUBMITTED_FOR_APPROVAL", "approval_request", req.id, c.complaint_number)
    db.commit()

    await hub.emit(
        "complaint.approval.submitted",
        {"request_id": req.id, "complaint_id": c.id, "complaint_number": c.complaint_number},
        target_roles=("DIRECTOR", "REGIONAL_MANAGER"),
    )
    await hub.emit(
        "approval.request.created",
        {"request_id": req.id, "complaint_id": c.id, "complaint_number": c.complaint_number},
        target_roles=("DIRECTOR", "REGIONAL_MANAGER"),
    )
    return {
        "request_id": req.id,
        "complaint_id": c.id,
        "approval_status": "PENDING_APPROVAL",
        "complaint_status": c.status,
        "pdf_version": doc.version,
    }


# ---------------- DIRECTOR RETURN & OFFICIAL DISPATCH ----------------


@router.post("/api/v1/director/approvals/{request_id}/return")
async def director_return_approval(
    request_id: str,
    payload: RejectIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(422, "Qaytarish sababi kamida 3 ta belgidan iborat bo‘lishi kerak")

    r = db.get(ApprovalRequest, request_id)
    if not r:
        raise HTTPException(404, "So‘rov topilmadi")
    if r.submitted_by == user.id:
        raise HTTPException(403, "O‘z yuborgan so‘rovni ko‘rib chiqish mumkin emas")

    now = utcnow()
    res = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == request_id, ApprovalRequest.approval_status == "PENDING_APPROVAL")
        .values(
            approval_status="RETURNED",
            reviewed_by=user.id,
            reviewed_at=now,
            rejection_reason=reason,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "So‘rov allaqachon ko‘rib chiqilgan")

    db.expire_all()
    r = db.get(ApprovalRequest, request_id)
    c = db.get(Complaint, r.complaint_id)
    if c:
        c.returned_reason = reason
        c.updated_at = now

    db.add(
        ApprovalHistory(
            id=str(uuid4()),
            approval_request_id=r.id,
            complaint_id=r.complaint_id,
            action="RETURNED",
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
            title="Murojaat qayta ishlash uchun qaytarildi",
            description=f"{c.complaint_number if c else r.complaint_id}: {reason}",
            notification_type="complaint.returned",
            related_complaint_id=r.complaint_id,
            related_approval_id=r.id,
            is_read=False,
            created_at=now,
        )
    )
    _audit(db, user, "APPROVAL_REQUEST_RETURNED", "approval_request", r.id, reason)
    db.commit()

    await hub.emit(
        "complaint.returned",
        {"request_id": r.id, "complaint_id": r.complaint_id, "reason": reason},
        target_roles=("REGIONAL_MANAGER", "DIRECTOR"),
    )
    return {"status": "RETURNED", "request_id": r.id, "reason": reason}


@router.post("/api/v1/dispatch/{complaint_id}")
async def dispatch_complaint(
    complaint_id: str,
    payload: DispatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR", "REGIONAL_MANAGER")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    approved_exists = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.complaint_id == c.id,
            ApprovalRequest.approval_status == "APPROVED",
        )
    )
    if not approved_exists:
        raise HTTPException(409, "Faqat direktor tasdiqlagan murojaat rasmiy yuborishga tayyorlanishi mumkin")

    org = db.get(Organization, c.primary_organization_id) if c.primary_organization_id else None
    try:
        dispatch = execute_dispatch(
            db,
            c,
            org,
            destination_system=payload.destination_system,
            actor=user,
            mode=payload.mode,
            manual_registration_number=payload.manual_registration_number,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    _audit(db, user, f"DISPATCH_{dispatch.transmission_status}", "complaint", c.id, dispatch.destination_system)
    db.commit()

    if dispatch.transmission_status == "DISPATCHED":
        await hub.emit("complaint.dispatched", {"complaint_id": c.id, "registration_number": dispatch.external_registration_number})
    elif dispatch.transmission_status == "DISPATCH_FAILED":
        await hub.emit("complaint.dispatch_failed", {"complaint_id": c.id, "error": dispatch.error_details})

    return {
        "id": dispatch.id,
        "complaint_id": c.id,
        "destination_system": dispatch.destination_system,
        "external_registration_number": dispatch.external_registration_number,
        "transmission_status": dispatch.transmission_status,
        "response_payload": dispatch.response_payload,
        "error_details": dispatch.error_details,
        "dispatched_at": dispatch.dispatched_at,
        "edo_configured": get_adapter("EDO_IJRO_UZ").is_configured(),
        "cabinet_configured": get_adapter("CABINET_PM2").is_configured(),
    }


@router.get("/api/v1/dispatch/{complaint_id}/status")
def dispatch_status(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(404, "Murojaat topilmadi")
    latest = db.scalar(
        select(ComplaintDispatch)
        .where(ComplaintDispatch.complaint_id == c.id)
        .order_by(desc(ComplaintDispatch.created_at))
    )
    return {
        "complaint_id": c.id,
        "dispatch_status": c.dispatch_status,
        "edo_configured": get_adapter("EDO_IJRO_UZ").is_configured(),
        "cabinet_configured": get_adapter("CABINET_PM2").is_configured(),
        "latest": {
            "id": latest.id,
            "destination_system": latest.destination_system,
            "external_registration_number": latest.external_registration_number,
            "transmission_status": latest.transmission_status,
            "response_payload": latest.response_payload,
            "error_details": latest.error_details,
            "dispatched_at": latest.dispatched_at,
            "created_at": latest.created_at,
        }
        if latest
        else None,
    }


@router.get("/api/v1/dispatch/{complaint_id}/history")
def dispatch_history(
    complaint_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    rows = db.scalars(
        select(ComplaintDispatch)
        .where(ComplaintDispatch.complaint_id == complaint_id)
        .order_by(desc(ComplaintDispatch.created_at))
    ).all()
    return [
        {
            "id": d.id,
            "destination_system": d.destination_system,
            "external_registration_number": d.external_registration_number,
            "transmission_status": d.transmission_status,
            "response_payload": d.response_payload,
            "error_details": d.error_details,
            "dispatched_at": d.dispatched_at,
            "created_at": d.created_at,
        }
        for d in rows
    ]


# ---------------- SYSTEM POLICIES ----------------


@router.get("/api/v1/policies")
def list_policies(
    db: Session = Depends(get_db),
    user: User = Depends(allow("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")),
):
    rows = db.scalars(select(SystemPolicy)).all()
    return [{"key": r.key, "value": r.value, "description": r.description, "updated_at": r.updated_at} for r in rows]


@router.patch("/api/v1/policies/{key}")
def update_policy(
    key: str,
    payload: PolicyUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(allow("DIRECTOR")),
):
    p = db.get(SystemPolicy, key)
    if not p:
        raise HTTPException(404, "Siyosat topilmadi")
    p.value = payload.value.strip()
    p.updated_by = user.id
    p.updated_at = utcnow()
    _audit(db, user, "SYSTEM_POLICY_UPDATED", "system_policy", key, p.value)
    db.commit()
    return {"key": p.key, "value": p.value, "description": p.description, "updated_at": p.updated_at}
