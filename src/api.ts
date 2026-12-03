import type {
  ApprovalDetailPayload,
  ApprovalRequestItem,
  AuthUser,
  CallItem,
  CategoryItem,
  CitizenItem,
  ComplaintAttachmentItem,
  ComplaintDetail,
  ComplaintItem,
  ComplaintsPageResponse,
  DirectorActivity,
  DirectorDashboardData,
  DirectorStatistics,
  DispatchItem,
  DistrictItem,
  MahallaItem,
  NotificationItem,
  OperatorAvailability,
  OperatorDashboardData,
  OrganizationItem,
  RegionItem,
  Role,
  RoutingRuleItem,
  RoutingTestResult,
  SubcategoryItem,
  SystemPolicyItem,
} from './types';

export const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

const ACCESS_KEY = 'uzbridge_access_token';
const REFRESH_KEY = 'uzbridge_refresh_token';
const USER_KEY = 'uzbridge_user';

export function getStoredTokens(): { access: string | null; refresh: string | null } {
  return {
    access: localStorage.getItem(ACCESS_KEY),
    refresh: localStorage.getItem(REFRESH_KEY),
  };
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function saveSession(access: string, refresh: string, user: AuthUser): void {
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(USER_KEY);
}

let refreshPromise: Promise<string | null> | null = null;

async function tryRefreshToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  const { refresh } = getStoredTokens();
  if (!refresh) return null;
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) {
        clearSession();
        return null;
      }
      const data = await res.json();
      saveSession(data.access_token, data.refresh_token || refresh, data.user);
      return data.access_token as string;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const { access } = getStoredTokens();
  const headers = new Headers(init.headers || {});
  if (access && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${access}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && retry && !path.startsWith('/api/v1/auth/login')) {
    const nextToken = await tryRefreshToken();
    if (nextToken) {
      return apiFetch<T>(path, init, false);
    }
  }
  if (!res.ok) {
    let message = `Xatolik (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      // ignore non-json error
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export interface ComplaintQueryParams {
  page?: number;
  page_size?: number;
  date_preset?: string;
  date_from?: string;
  date_to?: string;
  region_id?: string;
  district_id?: string;
  category_id?: string;
  subcategory_id?: string;
  organization_id?: string;
  status?: string;
  priority?: string;
  assignment_status?: string;
  approval_status?: string;
  q?: string;
  sort_by?: string;
  sort_dir?: string;
}

export const api = {
  // Auth
  async login(
    username: string,
    password: string
  ): Promise<{ access_token: string; refresh_token: string; role: Role; user: AuthUser }> {
    return apiFetch('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
  },
  async logout(): Promise<void> {
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    } finally {
      clearSession();
    }
  },
  me: () => apiFetch<AuthUser>('/api/v1/auth/me'),
  getProfile: () => apiFetch<AuthUser>('/api/v1/profile'),
  updateProfile: (payload: { full_name?: string; department?: string; region?: string; position?: string }) =>
    apiFetch<AuthUser>('/api/v1/profile', { method: 'PATCH', body: JSON.stringify(payload) }),
  health: () =>
    apiFetch<{ status: string; mode: string; telephony_connected: boolean; database: string; max_operator_seats: number; ai_provider?: string }>(
      '/api/v1/health'
    ),

  // Categories & Geography
  listCategories: (q = '') => apiFetch<CategoryItem[]>(`/api/v1/categories${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  listSubcategories: (catId: string) => apiFetch<SubcategoryItem[]>(`/api/v1/categories/${catId}/subcategories`),
  listRegions: () => apiFetch<RegionItem[]>('/api/v1/geography/regions'),
  listDistricts: (regionId: string) => apiFetch<DistrictItem[]>(`/api/v1/geography/regions/${regionId}/districts`),
  listMahallas: (districtId: string) => apiFetch<MahallaItem[]>(`/api/v1/geography/districts/${districtId}/mahallas`),

  // Citizens & Protected Personal Data
  listCitizens: () => apiFetch<CitizenItem[]>('/api/v1/citizens'),
  getCitizen: (id: string) => apiFetch<CitizenItem>(`/api/v1/citizens/${id}`),
  createCitizen: (payload: Record<string, unknown>) =>
    apiFetch<CitizenItem>('/api/v1/citizens', { method: 'POST', body: JSON.stringify(payload) }),
  patchCitizen: (id: string, payload: Record<string, unknown>) =>
    apiFetch<CitizenItem>(`/api/v1/citizens/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  getCitizenPassport: (id: string) =>
    apiFetch<{ citizen_id: string; passport_number: string; passport_masked: string }>(`/api/v1/citizens/${id}/passport`),

  // Calls
  listCalls: () => apiFetch<CallItem[]>('/api/v1/calls'),

  // Complaints & PDF & Attachments
  listComplaints: (params?: ComplaintQueryParams) => {
    const sp = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== '') sp.set(k, String(v));
      });
    }
    const qs = sp.toString();
    return apiFetch<ComplaintsPageResponse>(`/api/v1/complaints${qs ? `?${qs}` : ''}`);
  },
  getComplaint: (id: string) => apiFetch<ComplaintDetail>(`/api/v1/complaints/${id}`),
  createComplaint: (payload: Record<string, unknown>) =>
    apiFetch<ComplaintItem>('/api/v1/complaints', { method: 'POST', body: JSON.stringify(payload) }),
  patchComplaint: (id: string, payload: Record<string, unknown>) =>
    apiFetch(`/api/v1/complaints/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  classifyComplaint: (id: string) => apiFetch(`/api/v1/complaints/${id}/classify`, { method: 'POST' }),
  routeComplaint: (id: string) => apiFetch(`/api/v1/complaints/${id}/route`, { method: 'POST' }),
  assignComplaintOrg: (id: string, payload: { primary_organization_id: string; secondary_organization_ids?: string[]; reason?: string }) =>
    apiFetch(`/api/v1/complaints/${id}/assign`, { method: 'POST', body: JSON.stringify(payload) }),
  bulkComplaints: (complaint_ids: string[], action: 'generate_pdf' | 'assign_organization', organization_id?: string) =>
    apiFetch<{ processed: number }>('/api/v1/complaints/bulk', {
      method: 'POST',
      body: JSON.stringify({ complaint_ids, action, organization_id }),
    }),
  addOperatorNote: (complaintId: string, content: string, callId?: string | null) =>
    apiFetch(`/api/v1/complaints/${complaintId}/operator-notes`, {
      method: 'POST',
      body: JSON.stringify({ content, call_id: callId || null }),
    }),
  uploadAttachment: (complaintId: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiFetch<ComplaintAttachmentItem>(`/api/v1/complaints/${complaintId}/attachments`, {
      method: 'POST',
      body: fd,
    });
  },
  async downloadAttachment(complaintId: string, attId: string, filename: string): Promise<void> {
    const { access } = getStoredTokens();
    const res = await fetch(`${API_BASE}/api/v1/complaints/${complaintId}/attachments/${attId}/download`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!res.ok) throw new Error('Ilova faylini yuklab bo‘lmadi');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  },
  deleteAttachment: (complaintId: string, attId: string) =>
    apiFetch(`/api/v1/complaints/${complaintId}/attachments/${attId}`, { method: 'DELETE' }),
  generatePdfVersion: (complaintId: string, stage = 'MANAGER_REVIEWED', include_full_passport = false) =>
    apiFetch<{ status: string; document_id: string; version: number; url: string }>(
      `/api/v1/complaints/${complaintId}/generate-pdf`,
      { method: 'POST', body: JSON.stringify({ stage, include_full_passport }) }
    ),
  async openComplaintPdf(complaintId: string, version?: number): Promise<void> {
    if (!version) {
      const status = await apiFetch<{ status: string }>(`/api/v1/complaints/${complaintId}/pdf/status`);
      if (status.status !== 'READY') {
        await apiFetch(`/api/v1/complaints/${complaintId}/generate-pdf`, {
          method: 'POST',
          body: JSON.stringify({ stage: 'ORIGINAL_AI', include_full_passport: false }),
        });
      }
    }
    const { access } = getStoredTokens();
    const q = version ? `?version=${version}` : '';
    const res = await fetch(`${API_BASE}/api/v1/complaints/${complaintId}/pdf${q}`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!res.ok) {
      throw new Error('PDF hujjatini ochib bo‘lmadi');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener');
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  },
  async downloadComplaintPdf(complaintId: string, filename: string, version?: number): Promise<void> {
    const { access } = getStoredTokens();
    const q = version ? `?version=${version}` : '';
    const res = await fetch(`${API_BASE}/api/v1/complaints/${complaintId}/pdf/download${q}`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!res.ok) throw new Error('PDF yuklab olinmadi');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  },

  // Organizations & Routing
  listOrganizations: (params?: { active_only?: boolean; region_id?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.active_only) sp.set('active_only', 'true');
    if (params?.region_id) sp.set('region_id', params.region_id);
    if (params?.q) sp.set('q', params.q);
    const qs = sp.toString();
    return apiFetch<OrganizationItem[]>(`/api/v1/organizations${qs ? `?${qs}` : ''}`);
  },
  createOrganization: (payload: Record<string, unknown>) =>
    apiFetch<OrganizationItem>('/api/v1/organizations', { method: 'POST', body: JSON.stringify(payload) }),
  updateOrganization: (id: string, payload: Record<string, unknown>) =>
    apiFetch<OrganizationItem>(`/api/v1/organizations/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  listRoutingRules: () => apiFetch<RoutingRuleItem[]>('/api/v1/routing/rules'),
  createRoutingRule: (payload: Record<string, unknown>) =>
    apiFetch<RoutingRuleItem>('/api/v1/routing/rules', { method: 'POST', body: JSON.stringify(payload) }),
  updateRoutingRule: (id: string, payload: Record<string, unknown>) =>
    apiFetch<RoutingRuleItem>(`/api/v1/routing/rules/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  testRouting: (payload: { category_id?: string | null; subcategory_id?: string | null; region_id?: string | null; district_id?: string | null }) =>
    apiFetch<RoutingTestResult>('/api/v1/routing/test', { method: 'POST', body: JSON.stringify(payload) }),

  // Manager review & approval submissions
  managerReviewComplaint: (complaintId: string, payload: Record<string, unknown>) =>
    apiFetch(`/api/v1/manager/complaints/${complaintId}/review`, { method: 'POST', body: JSON.stringify(payload) }),
  managerSubmitApproval: (complaintId: string, payload: Record<string, unknown>) =>
    apiFetch(`/api/v1/manager/complaints/${complaintId}/submit-approval`, { method: 'POST', body: JSON.stringify(payload) }),
  submitApprovalRequest: (complaintId: string, proposed_status: string, manager_note: string) =>
    apiFetch<ApprovalRequestItem>(`/api/v1/complaints/${complaintId}/approval-requests`, {
      method: 'POST',
      body: JSON.stringify({ proposed_status, manager_note }),
    }),
  listManagerApprovals: (status?: string) =>
    apiFetch<ApprovalRequestItem[]>(`/api/v1/manager/approval-requests${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  cancelManagerApproval: (requestId: string) =>
    apiFetch(`/api/v1/manager/approval-requests/${requestId}/cancel`, { method: 'POST' }),

  // Director endpoints
  directorDashboard: () => apiFetch<DirectorDashboardData>('/api/v1/director/dashboard'),
  directorStatistics: () => apiFetch<DirectorStatistics>('/api/v1/director/statistics'),
  directorActivity: () => apiFetch<DirectorActivity>('/api/v1/director/activity'),
  directorApprovals: (params?: { status?: string; category?: string; proposed_status?: string; date_from?: string; date_to?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v) sp.set(k, v);
      });
    }
    const qs = sp.toString();
    return apiFetch<ApprovalRequestItem[]>(`/api/v1/director/approvals${qs ? `?${qs}` : ''}`);
  },
  directorApprovalDetail: (requestId: string) =>
    apiFetch<ApprovalDetailPayload>(`/api/v1/director/approvals/${requestId}`),
  directorApprove: (requestId: string) =>
    apiFetch<{ status: string; complaint_status: string; request_id: string; dispatch_status?: string }>(
      `/api/v1/director/approvals/${requestId}/approve`,
      { method: 'POST' }
    ),
  directorReject: (requestId: string, reason: string) =>
    apiFetch<{ status: string; request_id: string; reason: string; complaint_status: string }>(
      `/api/v1/director/approvals/${requestId}/reject`,
      { method: 'POST', body: JSON.stringify({ reason }) }
    ),
  directorReturn: (requestId: string, reason: string) =>
    apiFetch<{ status: string; request_id: string; reason: string }>(
      `/api/v1/director/approvals/${requestId}/return`,
      { method: 'POST', body: JSON.stringify({ reason }) }
    ),

  // Dispatch & Policies
  dispatchComplaint: (complaintId: string, payload: { destination_system: string; mode: string; manual_registration_number?: string }) =>
    apiFetch<DispatchItem & { edo_configured: boolean; cabinet_configured: boolean }>(
      `/api/v1/dispatch/${complaintId}`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  getDispatchStatus: (complaintId: string) =>
    apiFetch<{ complaint_id: string; dispatch_status: string; edo_configured: boolean; cabinet_configured: boolean; latest: DispatchItem | null }>(
      `/api/v1/dispatch/${complaintId}/status`
    ),
  listPolicies: () => apiFetch<SystemPolicyItem[]>('/api/v1/policies'),
  updatePolicy: (key: string, value: string) =>
    apiFetch<SystemPolicyItem>(`/api/v1/policies/${key}`, { method: 'PATCH', body: JSON.stringify({ value }) }),

  // Operator & AI Intake
  operatorMe: () => apiFetch<OperatorDashboardData['operator']>('/api/v1/operator/me'),
  operatorDashboard: () => apiFetch<OperatorDashboardData>('/api/v1/operator/dashboard'),
  operatorSetStatus: (status: OperatorAvailability) =>
    apiFetch<OperatorDashboardData['operator']>('/api/v1/operator/status', {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  operatorIncomingCalls: () => apiFetch<CallItem[]>('/api/v1/operator/incoming-calls'),
  operatorActiveCall: () => apiFetch<CallItem | null>('/api/v1/operator/active-call'),
  operatorCallHistory: () => apiFetch<CallItem[]>('/api/v1/operator/calls/history'),
  operatorAcceptCall: (callId: string) =>
    apiFetch<{ status: string; call: CallItem; telephony_mode: 'asterisk' | 'demo' }>(
      `/api/v1/operator/calls/${callId}/accept`,
      { method: 'POST' }
    ),
  operatorRejectCall: (callId: string) =>
    apiFetch<{ status: string }>(`/api/v1/operator/calls/${callId}/reject`, { method: 'POST' }),
  operatorMuteCall: (callId: string, muted?: boolean) =>
    apiFetch<{ call_id: string; is_muted: boolean }>(`/api/v1/operator/calls/${callId}/mute`, {
      method: 'POST',
      body: JSON.stringify(muted === undefined ? {} : { muted }),
    }),
  operatorHoldCall: (callId: string) =>
    apiFetch<{ status: string }>(`/api/v1/operator/calls/${callId}/hold`, { method: 'POST' }),
  operatorResumeCall: (callId: string) =>
    apiFetch<{ status: string }>(`/api/v1/operator/calls/${callId}/resume`, { method: 'POST' }),
  operatorEndCall: (callId: string) =>
    apiFetch<{ status: string; waiting_count: number; next_call: CallItem | null }>(
      `/api/v1/operator/calls/${callId}/end`,
      { method: 'POST' }
    ),
  operatorAddCallNote: (callId: string, content: string) =>
    apiFetch(`/api/v1/operator/calls/${callId}/notes`, {
      method: 'POST',
      body: JSON.stringify({ content }),
    }),
  aiCallIntake: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>('/api/v1/ai/call/intake', { method: 'POST', body: JSON.stringify(payload) }),
  simulateIncomingHandoff: (payload?: Partial<{ citizen_name: string; phone: string; category: string; priority: string; title: string; description: string }>) =>
    apiFetch<{ call_id: string; complaint_id: string; complaint_number: string; status: string; queued: boolean; waiting_count: number }>(
      '/api/v1/ai/call/simulate-handoff',
      { method: 'POST', body: JSON.stringify(payload || {}) }
    ),

  // Notifications
  listNotifications: () => apiFetch<{ unread_count: number; items: NotificationItem[] }>('/api/v1/notifications'),
  markNotificationRead: (id: string) => apiFetch(`/api/v1/notifications/${id}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () => apiFetch('/api/v1/notifications/read-all', { method: 'POST' }),
};

export function createRealtimeSocket(onEvent: (event: string, data: Record<string, unknown>) => void): () => void {
  const { access } = getStoredTokens();
  if (!access) return () => {};
  const wsBase = API_BASE.replace(/^http/, 'ws');
  let closed = false;
  let ws: WebSocket | null = null;
  let timer: number | undefined;

  const connect = () => {
    if (closed) return;
    ws = new WebSocket(`${wsBase}/api/v1/ws?token=${encodeURIComponent(access)}`);
    ws.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        if (parsed?.event) onEvent(parsed.event, parsed.data || {});
      } catch {
        // ignore malformed message
      }
    };
    ws.onclose = () => {
      if (!closed) {
        timer = window.setTimeout(connect, 4000);
      }
    };
  };
  connect();

  return () => {
    closed = true;
    if (timer) window.clearTimeout(timer);
    ws?.close();
  };
}
