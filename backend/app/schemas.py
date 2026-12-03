from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    region: str | None = Field(default=None, max_length=120)
    position: str | None = Field(default=None, max_length=160)


class CitizenIn(BaseModel):
    full_name: str = Field(default="", max_length=160)
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    middle_name: str = Field(default="", max_length=80)
    phone: str = Field(min_length=5, max_length=32)
    passport_number: str = Field(default="", max_length=32)
    gender: str = Field(default="Ko'rsatilmagan", max_length=32)
    birth_year: int | None = None
    employment_status: str = Field(default="Ko'rsatilmagan", max_length=64)
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    region: str = ""
    district: str = ""
    mahalla: str = ""
    street: str = ""
    house: str = ""
    apartment: str = ""
    address: str = ""
    email: str = ""
    consent_given: bool = True


class CitizenPatchIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    passport_number: str | None = None
    gender: str | None = None
    birth_year: int | None = None
    employment_status: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    street: str | None = None
    house: str | None = None
    apartment: str | None = None
    address: str | None = None
    email: str | None = None


class ComplaintIn(BaseModel):
    # Section A: Personal info
    citizen_id: str | None = None
    citizen_name: str = Field(default="", max_length=160)
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    middle_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=32)
    passport_number: str = Field(default="", max_length=32)
    gender: str = Field(default="Ko'rsatilmagan", max_length=32)
    birth_year: int | None = None
    employment_status: str = Field(default="Ko'rsatilmagan", max_length=64)
    consent_given: bool = True

    # Section B: Address
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    region: str = ""
    district: str = ""
    mahalla: str = ""
    street: str = ""
    house: str = ""
    apartment: str = ""
    address: str = ""

    # Section C: Complaint details
    complaint_type: str = "Shikoyat"
    category_id: str | None = None
    subcategory_id: str | None = None
    category: str = ""
    subcategory: str = ""
    title: str = Field(min_length=2, max_length=250)
    description: str = Field(min_length=2)
    incident_date: str = ""
    incident_location: str = ""
    target_entity_name: str = ""
    payment_amount: str = ""
    requested_resolution: str = ""
    additional_info: str = ""

    # Routing & processing options
    primary_organization_id: str | None = None
    secondary_organization_ids: list[str] = Field(default_factory=list)
    priority: str = "O‘rta"
    call_id: str | None = None
    source: str = "MANUAL_FORM"
    is_draft: bool = False
    auto_classify: bool = True
    auto_route: bool = True
    generate_pdf: bool = True
    is_demo: bool = False


class ComplaintPatchIn(BaseModel):
    title: str | None = None
    description: str | None = None
    manager_edited_text: str | None = None
    manager_formal_text: str | None = None
    category_id: str | None = None
    subcategory_id: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    priority: str | None = None
    incident_date: str | None = None
    incident_location: str | None = None
    target_entity_name: str | None = None
    payment_amount: str | None = None
    requested_resolution: str | None = None
    additional_info: str | None = None
    is_draft: bool | None = None


class AssignOrgIn(BaseModel):
    primary_organization_id: str | None = None
    secondary_organization_ids: list[str] = Field(default_factory=list)
    responsible_department: str = ""
    reason: str = ""


class ManagerReviewIn(BaseModel):
    # Optional personal detail corrections
    first_name: str | None = None
    last_name: str | None = None
    passport_number: str | None = None
    gender: str | None = None
    birth_year: int | None = None
    employment_status: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    address: str | None = None

    # Classification & routing corrections
    category_id: str | None = None
    subcategory_id: str | None = None
    primary_organization_id: str | None = None
    secondary_organization_ids: list[str] | None = None
    priority: str | None = None

    # Texts & note
    manager_edited_text: str | None = None
    manager_formal_text: str | None = None
    internal_note: str | None = None
    regenerate_pdf: bool = True


class SubmitApprovalReviewIn(ManagerReviewIn):
    proposed_status: str = "Rahbar tasdig'ida"
    manager_note: str = Field(min_length=3, max_length=2000)


class OrganizationIn(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    official_name: str = Field(min_length=2, max_length=240)
    short_name: str = Field(min_length=2, max_length=120)
    org_type: str = "Hududiy tashkilot"
    parent_organization_id: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    address: str = ""
    phone: str = ""
    email: str = ""
    responsible_department: str = ""
    responsible_staff: str = ""
    category_ids: list[str] = Field(default_factory=list)
    is_active: bool = True
    is_demo: bool = True


class OrganizationPatchIn(BaseModel):
    official_name: str | None = None
    short_name: str | None = None
    org_type: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    responsible_department: str | None = None
    responsible_staff: str | None = None
    is_active: bool | None = None


class RoutingRuleIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    category_id: str | None = None
    subcategory_id: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    primary_organization_id: str
    secondary_organization_ids: list[str] = Field(default_factory=list)
    fallback_organization_id: str | None = None
    priority_order: int = 100
    is_active: bool = True
    notes: str = ""


class RoutingRulePatchIn(BaseModel):
    name: str | None = None
    category_id: str | None = None
    subcategory_id: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    primary_organization_id: str | None = None
    secondary_organization_ids: list[str] | None = None
    fallback_organization_id: str | None = None
    priority_order: int | None = None
    is_active: bool | None = None
    notes: str | None = None


class RoutingTestIn(BaseModel):
    category_id: str | None = None
    subcategory_id: str | None = None
    region_id: str | None = None
    district_id: str | None = None


class DispatchIn(BaseModel):
    destination_system: str = "EDO_IJRO_UZ"
    mode: str = "prepare"  # prepare | manual_confirm
    manual_registration_number: str = ""


class PolicyUpdateIn(BaseModel):
    value: str


class GeneratePdfIn(BaseModel):
    stage: str = "MANAGER_REVIEWED"  # ORIGINAL_AI | MANAGER_REVIEWED | DIRECTOR_APPROVED
    include_full_passport: bool = False


class StatusIn(BaseModel):
    status: str


class HandoffIn(BaseModel):
    reason: str = Field(min_length=3)
    priority: str = "O‘rta"


class MuteIn(BaseModel):
    muted: bool | None = None


class OperatorNoteIn(BaseModel):
    content: str = Field(min_length=2, max_length=2000)
    call_id: str | None = None


class ApprovalIn(BaseModel):
    proposed_status: str = Field(min_length=2, max_length=60)
    manager_note: str = Field(min_length=3, max_length=2000)


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


class BulkActionIn(BaseModel):
    complaint_ids: list[str] = Field(min_length=1)
    action: str  # generate_pdf | assign_organization
    organization_id: str | None = None


class AICallIntakeIn(BaseModel):
    caller_phone: str = "+998901112233"
    language: str = "uz"
    transcript: str = Field(min_length=5)
    first_name: str | None = None
    last_name: str | None = None
    passport_number: str | None = None
    gender: str | None = None
    birth_year: int | None = None
    employment_status: str | None = None
    region_id: str | None = None
    district_id: str | None = None
    mahalla_id: str | None = None
    address: str | None = None
    confirmed_by_citizen: bool = True
    call_ended_early: bool = False
    transfer_to_operator: bool = False
    transfer_reason: str = ""


class SimulateCallIn(BaseModel):
    citizen_name: str = "Sherzod Rahmonov"
    phone: str = "+998907771122"
    region: str = "Toshkent shahri"
    district: str = "Mirzo Ulug‘bek tumani"
    category: str = "Ijtimoiy va moliyaviy xizmatlar, aloqa"
    priority: str = "Yuqori"
    title: str = "Internet xizmati uzilishi va operatorga ulanish so‘rovi"
    description: str = (
        "3 kundan beri uy interneti ishlamayapti, texnik yordam liniyasiga bog‘lanib bo‘lmadi. "
        "Operator bilan bevosita gaplashishni so‘rayman."
    )
    transfer_reason: str = "Fuqaro zudlik bilan operator bilan bog‘lanishni so‘radi (AI ishonch darajasi 0.58)"
