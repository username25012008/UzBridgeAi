export type Role = 'OPERATOR' | 'REGIONAL_MANAGER' | 'DIRECTOR';

export type ApprovalStatus = 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'RETURNED' | 'CANCELLED';
export type OperatorAvailability = 'ONLINE' | 'BUSY' | 'ON_CALL' | 'OFFLINE' | 'BREAK';

export interface AuthUser {
  id: string;
  username: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at?: string;
  last_login?: string | null;
  profile?: {
    extension?: string;
    availability_status?: OperatorAvailability;
    max_operator_seats?: number;
    department?: string;
    region?: string;
    position?: string;
  };
}

export interface SubcategoryItem {
  id: string;
  category_id: string;
  code: string;
  name_uz: string;
  name_ru: string;
  description: string;
  is_active: boolean;
}

export interface CategoryItem {
  id: string;
  code: string;
  name_uz: string;
  name_ru: string;
  description: string;
  is_active: boolean;
  subcategories: SubcategoryItem[];
}

export interface RegionItem {
  id: string;
  code: string;
  name_uz: string;
  name_ru: string;
}

export interface DistrictItem {
  id: string;
  region_id: string;
  code: string;
  name_uz: string;
  name_ru: string;
  district_type: string;
}

export interface MahallaItem {
  id: string;
  district_id: string;
  code: string;
  name_uz: string;
}

export interface OrganizationItem {
  id: string;
  code: string;
  official_name: string;
  short_name: string;
  org_type: string;
  parent_organization_id: string | null;
  region_id: string | null;
  region_name: string;
  district_id: string | null;
  district_name: string;
  address: string;
  phone: string;
  email: string;
  responsible_department: string;
  responsible_staff: string;
  is_active: boolean;
  is_demo: boolean;
  integration_type: string;
  category_ids: string[];
  departments: { id: string; name: string; head_name: string; phone: string }[];
}

export interface RoutingRuleItem {
  id: string;
  name: string;
  category_id: string | null;
  category_name: string;
  subcategory_id: string | null;
  subcategory_name: string;
  region_id: string | null;
  region_name: string;
  district_id: string | null;
  district_name: string;
  primary_organization_id: string;
  primary_organization_name: string;
  secondary_organization_ids: string[];
  fallback_organization_id: string | null;
  fallback_organization_name: string;
  priority_order: number;
  is_active: boolean;
  notes: string;
}

export interface RoutingTestResult {
  routing_status: string;
  assignment_status: string;
  rule_id: string | null;
  rule_name: string | null;
  tier: number;
  primary_organization_id: string | null;
  primary_organization_name: string | null;
  responsible_department: string;
  secondary_organization_ids: string[];
  confidence: number;
  explanation: string;
}

export interface CitizenItem {
  id: string;
  full_name: string;
  first_name?: string;
  last_name?: string;
  phone: string;
  passport_masked?: string;
  has_passport?: boolean;
  gender?: string;
  birth_date?: string | null;
  birth_year?: number | null;
  employment_status?: string;
  region_id?: string | null;
  district_id?: string | null;
  mahalla_id?: string | null;
  region: string;
  district: string;
  mahalla?: string;
  address?: string;
  email: string;
  created_at: string;
  complaints_count: number;
  resolved_count: number;
  calls_count: number;
}

export interface ComplaintNoteItem {
  id: string;
  content: string;
  author_id?: string;
  author_name?: string;
  author_role: string;
  note_type: string;
  created_at: string;
}

export interface ApprovalRequestItem {
  id: string;
  complaint_id: string;
  complaint_number: string;
  complaint_title: string;
  complaint_category: string;
  complaint_subcategory?: string;
  complaint_priority: string;
  official_complaint_status: string;
  primary_organization_name?: string;
  citizen_name: string;
  citizen_phone: string;
  citizen_region: string;
  citizen_district: string;
  submitted_by: string;
  submitted_by_name: string;
  current_status: string;
  proposed_status: string;
  manager_note: string;
  approval_status: ApprovalStatus;
  reviewed_by: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  rejection_reason: string;
  created_at: string;
  updated_at: string;
}

export interface ApprovalHistoryItem {
  id: string;
  approval_request_id: string;
  action: string;
  actor_name?: string;
  actor_role?: string;
  previous_status: string;
  new_status: string;
  comment: string;
  created_at: string;
}

export interface ComplaintItem {
  id: string;
  complaint_number: string;
  citizen_id: string | null;
  citizen_name: string;
  citizen_phone: string;
  citizen_passport_masked: string;
  citizen_region: string;
  citizen_district: string;
  region_id: string | null;
  district_id: string | null;
  mahalla_id: string | null;
  call_id: string | null;
  category_id: string | null;
  subcategory_id: string | null;
  complaint_type: string;
  title: string;
  description: string;
  category: string;
  subcategory: string;
  priority: string;
  status: string;
  sentiment: string;
  primary_organization_id: string | null;
  primary_organization_name: string;
  primary_organization_official_name: string;
  assignment_status: string;
  classification_status: string;
  routing_status: string;
  dispatch_status: string;
  source: string;
  is_draft: boolean;
  assigned_operator_id: string | null;
  assigned_operator_name: string;
  ai_summary: string;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  pdf_status: string;
  pdf_version: number;
  latest_approval_status: ApprovalStatus | null;
  pending_request_id: string | null;
  pending_proposed_status: string | null;
  notes_count: number;
}

export interface ComplaintKpis {
  total_complaints: number;
  today_complaints: number;
  new_complaints: number;
  ai_classified: number;
  routed_to_org: number;
  pending_approval: number;
  in_progress: number;
  resolved: number;
}

export interface ComplaintsPageResponse {
  items: ComplaintItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  kpis: ComplaintKpis;
}

export interface ComplaintAttachmentItem {
  id: string;
  file_name: string;
  mime_type: string;
  file_size: number;
  scan_status: string;
  created_at: string;
  download_url?: string;
}

export interface DocumentVersionItem {
  id: string;
  version: number;
  version_stage: string;
  file_name: string;
  file_size: number;
  created_at: string;
  url: string;
}

export interface DispatchItem {
  id: string;
  destination_system: string;
  external_registration_number: string;
  transmission_status: string;
  response_payload: string;
  error_details: string;
  dispatched_at: string | null;
  created_at: string;
}

export interface ComplaintDetail extends ComplaintItem {
  original_complaint_text: string;
  manager_edited_text: string;
  manager_formal_text: string;
  incident_date: string;
  incident_location: string;
  target_entity_name: string;
  payment_amount: string;
  requested_resolution: string;
  additional_info: string;
  original_address_text: string;
  responsible_department: string;
  returned_reason: string;
  missing_fields: string[];
  citizen: {
    id: string;
    full_name: string;
    first_name: string;
    last_name: string;
    phone: string;
    passport_masked: string;
    has_passport: boolean;
    gender: string;
    birth_date?: string | null;
    birth_year: number | null;
    employment_status: string;
    region: string;
    district: string;
    mahalla: string;
    address: string;
    email: string;
  } | null;
  primary_organization: {
    id: string;
    code: string;
    official_name: string;
    short_name: string;
    org_type: string;
    responsible_department: string;
    is_demo: boolean;
  } | null;
  secondary_organizations: { id: string; official_name: string; short_name: string }[];
  ai_analysis: {
    provider_name: string;
    model_name: string;
    category_code: string;
    subcategory_code: string;
    confidence: number;
    sentiment: string;
    priority: string;
    keywords: string[];
    recommended_action: string;
    routing_reason: string;
    summary: string;
    needs_manual_classification: boolean;
    created_at: string;
  } | null;
  routing_decisions: {
    id: string;
    assignment_method: string;
    routing_status: string;
    confidence: number;
    explanation: string;
    created_at: string;
  }[];
  call: {
    id: string;
    transcription: string;
    ai_summary: string;
    transfer_reason: string;
    started_at: string;
    duration_seconds: number;
  } | null;
  documents: {
    id: string;
    version: number;
    file_name: string;
    generation_status: string;
    file_size: number;
    created_at: string;
  }[];
  document_versions: DocumentVersionItem[];
  attachments: ComplaintAttachmentItem[];
  dispatches: DispatchItem[];
  status_history: {
    id: string;
    previous_status: string;
    new_status: string;
    actor_role: string;
    reason: string;
    created_at: string;
  }[];
  notes: ComplaintNoteItem[];
  approval_requests: ApprovalRequestItem[];
  approval_history: ApprovalHistoryItem[];
}

export interface ApprovalDetailPayload {
  request: ApprovalRequestItem;
  citizen: {
    id: string;
    full_name: string;
    first_name: string;
    last_name: string;
    birth_date: string | null;
    birth_year: number | null;
    phone: string;
    passport_masked?: string;
    region: string;
    district: string;
    mahalla?: string;
    address?: string;
    email: string;
  } | null;
  complaint: {
    id: string;
    complaint_number: string;
    title: string;
    description: string;
    manager_edited_text?: string;
    manager_formal_text?: string;
    category: string;
    subcategory?: string;
    priority: string;
    official_status: string;
    dispatch_status?: string;
    primary_organization_name?: string;
    sentiment: string;
    created_at: string;
    ai_summary: string;
    is_demo: boolean;
  };
  manager_request: {
    id: string;
    manager_name: string;
    manager_note: string;
    current_status: string;
    proposed_status: string;
    approval_status: ApprovalStatus;
    rejection_reason: string;
    reviewed_by_name: string | null;
    reviewed_at: string | null;
    created_at: string;
  };
  documents: {
    pdf_status: string;
    pdf_url: string;
    items: {
      id: string;
      version: number;
      file_name: string;
      generation_status: string;
      file_size: number;
      created_at: string;
    }[];
    attachments?: ComplaintAttachmentItem[];
    ai_summary: string;
    transcription: string;
    call_id: string | null;
  };
  history: {
    approval_history: ApprovalHistoryItem[];
    notes: ComplaintNoteItem[];
    requests: ApprovalRequestItem[];
  };
}

export interface CallItem {
  id: string;
  call_id: string;
  phone: string;
  caller_phone: string;
  caller_name: string;
  citizen_id: string | null;
  region: string;
  district: string;
  status: string;
  language?: string;
  ai_handled: boolean;
  transferred_to_operator: boolean;
  transfer_reason: string;
  transcription: string;
  summary: string;
  ai_summary: string;
  is_muted: boolean;
  duration_seconds: number;
  started_at: string;
  ended_at: string | null;
  priority: string;
  queue_status: string | null;
  queue_position?: number;
  complaint_id: string | null;
  complaint_number: string | null;
  complaint_title: string | null;
  complaint_category: string | null;
  complaint_subcategory?: string | null;
  complaint_status: string | null;
  complaint_description: string | null;
  pdf_status: string;
  notes: ComplaintNoteItem[];
  telephony_mode: 'asterisk' | 'demo';
}

export interface NotificationItem {
  id: string;
  title: string;
  description: string;
  notification_type: string;
  related_complaint_id: string | null;
  related_approval_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface OperatorDashboardData {
  operator: {
    id: string;
    user_id: string | null;
    name: string;
    extension: string;
    status: OperatorAvailability;
    active_call_id: string | null;
    waiting_count: number;
    max_operator_seats: number;
    telephony_mode: 'asterisk' | 'demo';
  };
  active_call: CallItem | null;
  waiting_calls_count: number;
  today_completed_calls: number;
  transferred_ai_calls: number;
  total_handled_calls: number;
  avg_handling_seconds: number;
  recent_calls: CallItem[];
  recent_complaints: ComplaintItem[];
}

export interface DirectorDashboardData {
  total_complaints: number;
  pending_approvals: number;
  approved_requests: number;
  rejected_requests: number;
  in_progress_complaints: number;
  resolved_complaints: number;
  demo_complaints_count: number;
  real_complaints_count: number;
  data_source: string;
}

export interface DirectorStatistics {
  by_status: { name: string; value: number }[];
  by_category: { name: string; value: number }[];
  by_region: { name: string; value: number }[];
  processing_trends: { date: string; total: number; resolved: number }[];
  approval_activity: { date: string; pending: number; approved: number; rejected: number }[];
  demo_count: number;
  real_count: number;
}

export interface DirectorActivity {
  staff: {
    user_id: string;
    full_name: string;
    role: Role;
    last_login: string | null;
    submitted_requests?: number;
    approved_requests?: number;
    rejected_requests?: number;
    pending_requests?: number;
    availability_status?: string;
    extension?: string;
    handled_calls?: number;
    completed_calls?: number;
    avg_handling_seconds?: number;
    reviewed_requests?: number;
    approved_count?: number;
    rejected_count?: number;
  }[];
  recent_approval_history: {
    id: string;
    complaint_id: string;
    complaint_number: string;
    action: string;
    actor_name: string;
    actor_role: string;
    previous_status: string;
    new_status: string;
    comment: string;
    created_at: string;
  }[];
  recent_audit_logs: {
    id: string;
    action: string;
    actor_role: string;
    entity_type: string;
    entity_id: string;
    details: string;
    created_at: string;
  }[];
}

export interface SystemPolicyItem {
  key: string;
  value: string;
  description: string;
  updated_at: string;
}
