/**
 * API client — wraps fetch with JWT auth and structured error handling.
 */
const API_BASE = '/api';

function getToken(): string | null {
  return localStorage.getItem('access_token');
}

interface ApiError {
  code: string;
  message: string;
  trace_id?: string;
}

export class ApiException extends Error {
  code: string;
  statusCode: number;
  traceId?: string;

  constructor(code: string, message: string, statusCode: number, traceId?: string) {
    super(message);
    this.code = code;
    this.statusCode = statusCode;
    this.traceId = traceId;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  idempotencyKey?: string,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };

  const token = getToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  if (idempotencyKey) {
    headers['Idempotency-Key'] = idempotencyKey;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401) {
    // Token expired or invalid — clear and redirect
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
    if (window.location.pathname !== '/login') {
      window.location.href = '/login';
    }
    throw new ApiException('UNAUTHORIZED', '请重新登录', 401);
  }

  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    throw new ApiException(
      data.code || 'UNKNOWN',
      data.message || '请求失败',
      res.status,
      data.trace_id,
    );
  }

  return data as T;
}

// --- Auth ---
export interface LoginParams {
  email: string;
  password: string;
}

export interface UserInfo {
  id: string;
  name: string;
  email: string;
  role: string;
  quota_limit: number;
  is_approved: boolean;
}

export interface LoginResult {
  access_token: string;
  token_type: string;
  user: UserInfo;
}

export function login(params: LoginParams): Promise<LoginResult> {
  return request('/auth/login', { method: 'POST', body: JSON.stringify(params) });
}

// --- Registration ---
export interface RegisterParams {
  name: string;
  email: string;
  password: string;
}

export function register(params: RegisterParams): Promise<{ message: string }> {
  return request('/auth/register', { method: 'POST', body: JSON.stringify(params) });
}

// --- Approvals (manager only) ---
export interface ApprovalUser {
  id: string;
  name: string;
  email: string;
  role: string;
  created_at: string;
}

export function getPendingApprovals(): Promise<ApprovalUser[]> {
  return request('/auth/pending-approvals');
}

export function getPendingApprovalsCount(): Promise<{ count: number }> {
  return request('/auth/pending-approvals-count');
}

export function approveUser(userId: string): Promise<{ message: string }> {
  return request(`/auth/approve/${userId}`, { method: 'POST' });
}

export function rejectUser(userId: string): Promise<{ message: string }> {
  return request(`/auth/reject/${userId}`, { method: 'POST' });
}

export function deleteUser(userId: string): Promise<{ message: string }> {
  return request(`/auth/users/${userId}`, { method: 'DELETE' });
}

// --- Leads ---
export interface LeadOut {
  id: string;
  parent_name: string;
  phone: string;
  child_grade: string;
  source: string;
  intention_level: string;
  status: string;
  owner_id: string | null;
  owner_name: string | null;
  last_followup_at: string | null;
  entered_pool_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface ClaimResult {
  success: boolean;
  lead: LeadOut | null;
  message: string;
}

export interface FollowUpOut {
  id: string;
  lead_id: string;
  sales_id: string;
  method: string;
  content: string;
  next_followup_at: string | null;
  created_at: string;
}

export interface StatsOverview {
  total_leads: number;
  pool_leads: number;
  sales_stats: SalesStats[];
  status_distribution: Record<string, number>;
  today_claims: number;
  today_followups: number;
}

export interface SalesStats {
  sales_id: string;
  sales_name: string;
  lead_count: number;
  new_count: number;
  following_count: number;
  won_count: number;
  lost_count: number;
  today_claims: number;
  today_followups: number;
}

export function getPoolLeads(params: {
  page?: number;
  size?: number;
  source?: string;
  child_grade?: string;
  intention_level?: string;
}): Promise<PaginatedResponse<LeadOut>> {
  const sp = new URLSearchParams();
  if (params.page) sp.set('page', String(params.page));
  if (params.size) sp.set('size', String(params.size));
  if (params.source) sp.set('source', params.source);
  if (params.child_grade) sp.set('child_grade', params.child_grade);
  if (params.intention_level) sp.set('intention_level', params.intention_level);
  return request(`/leads/pool?${sp.toString()}`);
}

export function claimLead(
  leadId: string,
  idempotencyKey: string,
): Promise<ClaimResult> {
  return request(`/leads/${leadId}/claim`, { method: 'POST' }, idempotencyKey);
}

export function getMyLeads(params: {
  page?: number;
  size?: number;
  status?: string;
}): Promise<PaginatedResponse<LeadOut>> {
  const sp = new URLSearchParams();
  if (params.page) sp.set('page', String(params.page));
  if (params.size) sp.set('size', String(params.size));
  if (params.status) sp.set('status', params.status);
  return request(`/leads/mine?${sp.toString()}`);
}

export function followUpLead(
  leadId: string,
  body: {
    method: string;
    content: string;
    next_followup_at?: string;
    new_status?: string;
  },
  idempotencyKey: string,
): Promise<any> {
  return request(`/leads/${leadId}/follow-up`, {
    method: 'POST',
    body: JSON.stringify(body),
  }, idempotencyKey);
}

export function releaseLead(leadId: string): Promise<any> {
  return request(`/leads/${leadId}/release`, { method: 'POST' });
}

export function getStatsOverview(): Promise<StatsOverview> {
  return request('/stats/overview');
}

// --- Lead soft-delete (manager only) ---
export function deleteLead(leadId: string): Promise<{ message: string }> {
  return request(`/leads/${leadId}/delete`, { method: 'POST' });
}

// --- Recycle bin (manager only) ---
export interface RecycleBinItem {
  id: string;
  parent_name: string;
  phone: string;
  child_grade: string;
  source: string | null;
  intention_level: string | null;
  status: string | null;
  owner_name: string | null;
  deleted_at: string;
  days_left: number;
}

export interface RecycleBinResponse {
  items: RecycleBinItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export function getRecycleBin(params: {
  page?: number;
  size?: number;
}): Promise<RecycleBinResponse> {
  const sp = new URLSearchParams();
  if (params.page) sp.set('page', String(params.page));
  if (params.size) sp.set('size', String(params.size));
  return request(`/leads/recycle-bin?${sp.toString()}`);
}

export function restoreLead(leadId: string): Promise<{ message: string }> {
  return request(`/leads/${leadId}/restore`, { method: 'POST' });
}

// --- Notifications ---
export interface NotificationItem {
  id: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export function getUnreadNotificationCount(): Promise<{ count: number }> {
  return request('/notifications/unread-count');
}

export function getNotifications(params: {
  page?: number;
  size?: number;
}): Promise<NotificationListResponse> {
  const sp = new URLSearchParams();
  if (params.page) sp.set('page', String(params.page));
  if (params.size) sp.set('size', String(params.size));
  return request(`/notifications?${sp.toString()}`);
}

export function markNotificationRead(notificationId: string): Promise<{ message: string }> {
  return request(`/notifications/${notificationId}/read`, { method: 'POST' });
}

export function markAllNotificationsRead(): Promise<{ message: string }> {
  return request('/notifications/read-all', { method: 'POST' });
}

// --- Sales detail (manager only) ---
export interface FollowUpDetail {
  id: string;
  method: string | null;
  content: string;
  created_at: string;
}

export interface SalesLeadDetail {
  id: string;
  parent_name: string;
  phone: string;
  child_grade: string;
  source: string | null;
  intention_level: string | null;
  status: string | null;
  follow_ups: FollowUpDetail[];
}

export interface SalesDetailResponse {
  sales_id: string;
  sales_name: string;
  leads: SalesLeadDetail[];
}

export function getSalesLeadsDetail(salesId: string): Promise<SalesDetailResponse> {
  return request(`/leads/sales/${salesId}/detail`);
}

export function submitSuggestion(salesId: string, suggestion: string): Promise<{ message: string }> {
  return request(`/leads/sales/${salesId}/suggest`, {
    method: 'POST',
    body: JSON.stringify({ suggestion }),
  });
}
