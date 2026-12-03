from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


VALID_ROLES = ("OPERATOR", "REGIONAL_MANAGER", "DIRECTOR")
APPROVAL_STATUSES = ("PENDING_APPROVAL", "APPROVED", "REJECTED", "RETURNED", "CANCELLED")
OPERATOR_STATUSES = ("ONLINE", "BUSY", "ON_CALL", "OFFLINE", "BREAK")

COMPLAINT_STATUSES = (
    "Yangi",
    "AI tomonidan qabul qilindi",
    "Tasniflanmoqda",
    "Qo'lda tekshirish kerak",
    "Tashkilot belgilanmagan",
    "Menedjer ko'rib chiqmoqda",
    "Rahbar tasdig'ida",
    "Tasdiqlandi",
    "Rad etildi",
    "Tashkilotga yuborildi",
    "Jarayonda",
    "Javob olindi",
    "Hal etildi",
    "Yopildi",
    # Preserved legacy labels for backward compatibility
    "Ko‘rib chiqilmoqda",
    "Qo‘shimcha ma'lumot kerak",
    "Tegishli tashkilotga yuborildi",
)

ASSIGNMENT_STATUSES = ("UNASSIGNED", "AI_RECOMMENDED", "ASSIGNED", "MANUALLY_CHANGED")
GENDER_OPTIONS = ("Erkak", "Ayol", "Ko'rsatilmagan", "NOT_PROVIDED")
EMPLOYMENT_OPTIONS = (
    "Ishlaydi",
    "Vaqtincha ishsiz",
    "Talaba",
    "Tadbirkor",
    "Pensiyada",
    "Boshqa",
    "Ko'rsatilmagan",
    "NOT_PROVIDED",
)


# ---------------- GEOGRAPHY DIRECTORY ----------------


class Region(Base):
    __tablename__ = "regions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(120), unique=True)
    name_ru: Mapped[str] = mapped_column(String(120), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class District(Base):
    __tablename__ = "districts"
    __table_args__ = (UniqueConstraint("region_id", "name_uz"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    region_id: Mapped[str] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(120))
    name_ru: Mapped[str] = mapped_column(String(120), default="")
    district_type: Mapped[str] = mapped_column(String(32), default="tuman")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class Mahalla(Base):
    __tablename__ = "mahallas"
    __table_args__ = (UniqueConstraint("district_id", "name_uz"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    district_id: Mapped[str] = mapped_column(ForeignKey("districts.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(140))
    name_ru: Mapped[str] = mapped_column(String(140), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


# ---------------- OFFICIAL CATEGORY DIRECTORY ----------------


class ComplaintCategory(Base):
    __tablename__ = "complaint_categories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(160))
    name_ru: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    routing_hint: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class ComplaintSubcategory(Base):
    __tablename__ = "complaint_subcategories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("complaint_categories.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(200))
    name_ru: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    routing_hint: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


# ---------------- USERS & ROLE PROFILES ----------------


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(32), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OperatorProfile(Base):
    __tablename__ = "operator_profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    extension: Mapped[str] = mapped_column(String(32), unique=True)
    availability_status: Mapped[str] = mapped_column(String(20), default="ONLINE")


class RegionalManagerProfile(Base):
    __tablename__ = "regional_manager_profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    department: Mapped[str] = mapped_column(String(160), default="Hududiy murojaatlar boshqarmasi")
    region: Mapped[str] = mapped_column(String(120), default="Toshkent shahri")


class DirectorProfile(Base):
    __tablename__ = "director_profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[str] = mapped_column(String(160), default="Bosh direktor")
    department: Mapped[str] = mapped_column(String(160), default="Markaziy boshqaruv")


# ---------------- ORGANIZATION DIRECTORY & ROUTING ----------------


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    official_name: Mapped[str] = mapped_column(String(240))
    short_name: Mapped[str] = mapped_column(String(120))
    org_type: Mapped[str] = mapped_column(String(80), default="Hududiy tashkilot")
    parent_organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_org_parent", use_alter=True), nullable=True
    )
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    district_id: Mapped[str | None] = mapped_column(ForeignKey("districts.id"), nullable=True, index=True)
    address: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    responsible_department: Mapped[str] = mapped_column(String(160), default="")
    responsible_staff: Mapped[str] = mapped_column(String(160), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    integration_type: Mapped[str] = mapped_column(String(48), default="NONE")
    integration_config: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class OrganizationDepartment(Base):
    __tablename__ = "organization_departments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    head_name: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class OrganizationCategoryAssignment(Base):
    __tablename__ = "organization_category_assignments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("complaint_categories.id", ondelete="CASCADE"), index=True)
    subcategory_id: Mapped[str | None] = mapped_column(
        ForeignKey("complaint_subcategories.id", ondelete="CASCADE"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class RoutingRule(Base):
    __tablename__ = "routing_rules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[str | None] = mapped_column(ForeignKey("complaint_categories.id"), nullable=True, index=True)
    subcategory_id: Mapped[str | None] = mapped_column(
        ForeignKey("complaint_subcategories.id"), nullable=True, index=True
    )
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    district_id: Mapped[str | None] = mapped_column(ForeignKey("districts.id"), nullable=True, index=True)
    primary_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    secondary_organization_ids: Mapped[str] = mapped_column(Text, default="[]")
    fallback_organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    priority_order: Mapped[int] = mapped_column(Integer, default=100, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# ---------------- CITIZENS & PERSONAL DATA ----------------


class Citizen(Base):
    __tablename__ = "citizens"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    first_name: Mapped[str] = mapped_column(String(80), default="")
    last_name: Mapped[str] = mapped_column(String(80), default="")
    middle_name: Mapped[str] = mapped_column(String(80), default="")
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    district_id: Mapped[str | None] = mapped_column(ForeignKey("districts.id"), nullable=True, index=True)
    mahalla_id: Mapped[str | None] = mapped_column(ForeignKey("mahallas.id"), nullable=True, index=True)
    region: Mapped[str] = mapped_column(String(120), default="")
    district: Mapped[str] = mapped_column(String(120), default="")
    mahalla: Mapped[str] = mapped_column(String(140), default="")
    address: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class CitizenPersonalData(Base):
    __tablename__ = "citizen_personal_data"
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.id", ondelete="CASCADE"), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(80), default="NOT_PROVIDED")
    last_name: Mapped[str] = mapped_column(String(80), default="NOT_PROVIDED")
    middle_name: Mapped[str] = mapped_column(String(80), default="")
    encrypted_passport_number: Mapped[str] = mapped_column(Text, default="")
    passport_masked: Mapped[str] = mapped_column(String(32), default="NOT_PROVIDED")
    gender: Mapped[str] = mapped_column(String(32), default="Ko'rsatilmagan")
    birth_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employment_status: Mapped[str] = mapped_column(String(64), default="Ko'rsatilmagan")
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id"), nullable=True)
    district_id: Mapped[str | None] = mapped_column(ForeignKey("districts.id"), nullable=True)
    mahalla_id: Mapped[str | None] = mapped_column(ForeignKey("mahallas.id"), nullable=True)
    street: Mapped[str] = mapped_column(String(140), default="")
    house: Mapped[str] = mapped_column(String(40), default="")
    apartment: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(255), default="")
    consent_given: Mapped[bool] = mapped_column(Boolean, default=True)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# ---------------- CALLS & OPERATOR ----------------


class Call(Base):
    __tablename__ = "calls"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    caller_phone: Mapped[str] = mapped_column(String(32), index=True)
    citizen_id: Mapped[str | None] = mapped_column(ForeignKey("citizens.id"), nullable=True, index=True)
    complaint_id: Mapped[str | None] = mapped_column(
        ForeignKey("complaints.id", name="fk_calls_complaint_id", use_alter=True), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(48), default="AI_ANSWERING", index=True)
    language: Mapped[str] = mapped_column(String(16), default="uz")
    ai_handled: Mapped[bool] = mapped_column(Boolean, default=True)
    transferred_to_operator: Mapped[bool] = mapped_column(Boolean, default=False)
    transfer_reason: Mapped[str] = mapped_column(Text, default="")
    transcription: Mapped[str] = mapped_column(Text, default="")
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    is_muted: Mapped[bool] = mapped_column(Boolean, default=False)
    handled_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Operator(Base):
    __tablename__ = "operators"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, unique=True)
    name: Mapped[str] = mapped_column(String(160))
    extension: Mapped[str] = mapped_column(String(32), unique=True)
    availability_status: Mapped[str] = mapped_column(String(20), default="OFFLINE")
    active_call_id: Mapped[str | None] = mapped_column(
        ForeignKey("calls.id", name="fk_operators_active_call_id", use_alter=True), nullable=True, unique=True
    )


class QueueEntry(Base):
    __tablename__ = "call_queue"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), unique=True)
    priority: Mapped[str] = mapped_column(String(32), default="O‘rta")
    status: Mapped[str] = mapped_column(String(32), default="WAITING", index=True)
    entered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------- COMPLAINTS & WORKFLOW ENTITIES ----------------


class Complaint(Base):
    __tablename__ = "complaints"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_number: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    citizen_id: Mapped[str | None] = mapped_column(ForeignKey("citizens.id"), nullable=True, index=True)
    call_id: Mapped[str | None] = mapped_column(ForeignKey("calls.id"), nullable=True)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("complaint_categories.id"), nullable=True, index=True)
    subcategory_id: Mapped[str | None] = mapped_column(
        ForeignKey("complaint_subcategories.id"), nullable=True, index=True
    )
    complaint_type: Mapped[str] = mapped_column(String(80), default="Shikoyat")
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[str] = mapped_column(Text)
    original_complaint_text: Mapped[str] = mapped_column(Text, default="")
    manager_edited_text: Mapped[str] = mapped_column(Text, default="")
    manager_formal_text: Mapped[str] = mapped_column(Text, default="")
    incident_date: Mapped[str] = mapped_column(String(40), default="")
    incident_location: Mapped[str] = mapped_column(String(255), default="")
    target_entity_name: Mapped[str] = mapped_column(String(200), default="")
    payment_amount: Mapped[str] = mapped_column(String(64), default="")
    requested_resolution: Mapped[str] = mapped_column(Text, default="")
    additional_info: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(160), default="Boshqa murojaatlar", index=True)
    subcategory: Mapped[str] = mapped_column(String(200), default="")
    priority: Mapped[str] = mapped_column(String(32), default="O‘rta", index=True)
    status: Mapped[str] = mapped_column(String(60), default="Yangi", index=True)
    sentiment: Mapped[str] = mapped_column(String(32), default="Neytral")
    region_id: Mapped[str | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    district_id: Mapped[str | None] = mapped_column(ForeignKey("districts.id"), nullable=True, index=True)
    mahalla_id: Mapped[str | None] = mapped_column(ForeignKey("mahallas.id"), nullable=True, index=True)
    original_address_text: Mapped[str] = mapped_column(String(255), default="")
    primary_organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    secondary_organization_ids: Mapped[str] = mapped_column(Text, default="[]")
    responsible_department: Mapped[str] = mapped_column(String(160), default="")
    assignment_status: Mapped[str] = mapped_column(String(32), default="UNASSIGNED", index=True)
    classification_status: Mapped[str] = mapped_column(String(40), default="PENDING", index=True)
    routing_status: Mapped[str] = mapped_column(String(40), default="PENDING", index=True)
    dispatch_status: Mapped[str] = mapped_column(String(32), default="NOT_READY", index=True)
    source: Mapped[str] = mapped_column(String(32), default="MANUAL_FORM")
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    missing_fields: Mapped[str] = mapped_column(Text, default="[]")
    returned_reason: Mapped[str] = mapped_column(Text, default="")
    assigned_operator_id: Mapped[str | None] = mapped_column(ForeignKey("operators.id"), nullable=True)
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ComplaintAIAnalysis(Base):
    __tablename__ = "complaint_ai_analysis"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    provider_name: Mapped[str] = mapped_column(String(64), default="demo")
    model_name: Mapped[str] = mapped_column(String(120), default="uzbridge-demo-classifier")
    raw_json: Mapped[str] = mapped_column(Text, default="{}")
    validated_json: Mapped[str] = mapped_column(Text, default="{}")
    category_code: Mapped[str] = mapped_column(String(48), default="")
    subcategory_code: Mapped[str] = mapped_column(String(64), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    sentiment: Mapped[str] = mapped_column(String(32), default="Neytral")
    priority: Mapped[str] = mapped_column(String(32), default="O‘rta")
    keywords: Mapped[str] = mapped_column(Text, default="[]")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    legal_references: Mapped[str] = mapped_column(Text, default="[]")
    routing_reason: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    needs_manual_classification: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class RoutingDecision(Base):
    __tablename__ = "routing_decisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("routing_rules.id"), nullable=True)
    primary_organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    secondary_organization_ids: Mapped[str] = mapped_column(Text, default="[]")
    assignment_method: Mapped[str] = mapped_column(String(32), default="RULE_ENGINE")
    routing_status: Mapped[str] = mapped_column(String(40), default="ASSIGNED")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ComplaintAssignment(Base):
    __tablename__ = "complaint_assignments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("organization_departments.id"), nullable=True)
    role_type: Mapped[str] = mapped_column(String(24), default="PRIMARY")
    assigned_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    method: Mapped[str] = mapped_column(String(32), default="RULE_ENGINE")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ComplaintStatusHistory(Base):
    __tablename__ = "complaint_status_history"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    previous_status: Mapped[str] = mapped_column(String(60), default="")
    new_status: Mapped[str] = mapped_column(String(60))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(32), default="SYSTEM")
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ComplaintAttachment(Base):
    __tablename__ = "complaint_attachments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    scan_status: Mapped[str] = mapped_column(String(32), default="CLEAN_LOCAL_CHECK")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ComplaintDocument(Base):
    __tablename__ = "complaint_documents"
    __table_args__ = (UniqueConstraint("complaint_id", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    file_name: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500), default="")
    mime_type: Mapped[str] = mapped_column(String(80), default="application/pdf")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    generation_status: Mapped[str] = mapped_column(String(20), default="GENERATING")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ComplaintDocumentVersion(Base):
    __tablename__ = "complaint_document_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("complaint_documents.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    version_stage: Mapped[str] = mapped_column(String(32), default="ORIGINAL_AI")
    file_name: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    includes_full_passport: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("ix_approval_requests_complaint_status", "complaint_id", "approval_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id"), index=True)
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    current_status: Mapped[str] = mapped_column(String(60), default="Yangi")
    proposed_status: Mapped[str] = mapped_column(String(60))
    manager_note: Mapped[str] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(24), default="PENDING_APPROVAL", index=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ApprovalHistory(Base):
    __tablename__ = "approval_history"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    approval_request_id: Mapped[str] = mapped_column(ForeignKey("approval_requests.id"), index=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id"), index=True)
    action: Mapped[str] = mapped_column(String(24))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    previous_status: Mapped[str] = mapped_column(String(60))
    new_status: Mapped[str] = mapped_column(String(60), default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ComplaintDispatch(Base):
    __tablename__ = "complaint_dispatches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    destination_system: Mapped[str] = mapped_column(String(48), default="MANUAL_PDF_EXPORT")
    external_registration_number: Mapped[str] = mapped_column(String(120), default="")
    transmission_status: Mapped[str] = mapped_column(String(32), default="READY_FOR_DISPATCH", index=True)
    dispatched_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    response_payload: Mapped[str] = mapped_column(Text, default="")
    error_details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_recipient_read", "recipient_user_id", "is_read"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    recipient_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    notification_type: Mapped[str] = mapped_column(String(64), index=True)
    related_complaint_id: Mapped[str | None] = mapped_column(ForeignKey("complaints.id"), nullable=True)
    related_approval_id: Mapped[str | None] = mapped_column(ForeignKey("approval_requests.id"), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ComplaintNote(Base):
    __tablename__ = "complaint_notes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    call_id: Mapped[str | None] = mapped_column(ForeignKey("calls.id"), nullable=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    author_role: Mapped[str] = mapped_column(String(32))
    note_type: Mapped[str] = mapped_column(String(32), default="OPERATOR_NOTE")
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class SystemPolicy(Base):
    __tablename__ = "system_policies"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(32), default="")
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(60), index=True)
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
