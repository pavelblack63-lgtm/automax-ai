const API_URL = import.meta.env.VITE_API_URL || '/api/v1';
let accessToken: string | null = null;
let selectedOrganizationId: number | null = null;

export interface OrganizationOption {id: number; name: string; timezone: string}

export interface BookingSummary {
  id: number;
  branch_id: number;
  service_id: number;
  starts_at: string;
  ends_at: string;
  status: string;
  source: string;
}

export interface Overview {
  date: string;
  timezone: string;
  bookings_today: number;
  confirmed_today: number;
  pending_today: number;
  cancelled_today: number;
  upcoming: BookingSummary[];
  integrations: {provider: string; is_active: boolean; last_event_at: string | null}[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
  if (selectedOrganizationId !== null) headers.set('X-Organization-ID', String(selectedOrganizationId));
  const response = await fetch(`${API_URL}${path}`, {credentials: 'include', ...init, headers});
  if (!response.ok) throw new Error(`API error: ${response.status}`);
  return response.json() as Promise<T>;
}

export async function login(email: string, password: string): Promise<void> {
  const response = await fetch(`${API_URL}/auth/login`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email, password}),
  });
  if (!response.ok) throw new Error('Неверный email или пароль');
  const data = await response.json() as {access_token: string};
  accessToken = data.access_token;
}

export function getHealth(): Promise<{status: string; service: string}> {
  return request('/health');
}

export function getOrganizations(): Promise<OrganizationOption[]> {
  return request('/organizations');
}

export function setOrganizationId(id: number): void {
  selectedOrganizationId = id;
}

export function getOverview(): Promise<Overview> {
  return request('/overview');
}

export function getBookings(params: {status?: string; branch_id?: number; date_from?: string; date_to?: string} = {}): Promise<any[]> {
  const query = new URLSearchParams();
  if (params.status) query.set('status', params.status);
  if (params.branch_id) query.set('branch_id', String(params.branch_id));
  if (params.date_from) query.set('date_from', params.date_from);
  if (params.date_to) query.set('date_to', params.date_to);
  return request(`/bookings${query.size ? `?${query.toString()}` : ''}`);
}

export function getCalendar(params: {branch_id: number; date_from: string; date_to: string; service_id?: number; employee_id?: number; resource_id?: number}): Promise<{timezone: string; bookings: BookingSummary[]; slots: string[]}> {
  const query = new URLSearchParams({branch_id: String(params.branch_id), date_from: params.date_from, date_to: params.date_to});
  if (params.service_id) query.set('service_id', String(params.service_id));
  if (params.employee_id) query.set('employee_id', String(params.employee_id));
  if (params.resource_id) query.set('resource_id', String(params.resource_id));
  return request(`/calendar?${query.toString()}`);
}

export function getAvailability(params: {branch_id: number; service_id: number; employee_id?: number; resource_id?: number; date_from?: string; date_to?: string}): Promise<{slots: string[]; timezone: string}> {
  const query = new URLSearchParams({branch_id: String(params.branch_id), service_id: String(params.service_id)});
  if (params.employee_id) query.set('employee_id', String(params.employee_id));
  if (params.resource_id) query.set('resource_id', String(params.resource_id));
  if (params.date_from) query.set('date_from', params.date_from);
  if (params.date_to) query.set('date_to', params.date_to);
  return request(`/availability?${query.toString()}`);
}

export function getBranches(): Promise<any[]> { return request('/branches'); }
export function getServices(includeArchived = false): Promise<any[]> { return request(`/services?include_archived=${includeArchived}`); }
export function getEmployees(includeArchived = false): Promise<any[]> { return request(`/employees?include_archived=${includeArchived}`); }
export function getResources(includeArchived = false): Promise<any[]> { return request(`/resources?include_archived=${includeArchived}`); }
export function getUsers(): Promise<any[]> { return request('/users'); }
export function getIntegrations(): Promise<any[]> { return request('/integrations/status'); }

export function cancelBooking(id: number, reason?: string): Promise<any> {
  return request(`/bookings/${id}/cancel`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({reason: reason || null})});
}

export function rescheduleBooking(id: number, starts_at: string): Promise<any> {
  return request(`/bookings/${id}/reschedule`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({starts_at})});
}

export function createBranch(payload: {name: string; address?: string; phone?: string; timezone?: string}): Promise<any> {
  return request('/branches', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function createService(payload: any): Promise<any> {
  return request('/services', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function updateService(id: number, payload: any): Promise<any> {
  return request(`/services/${id}`, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function createEmployee(payload: any): Promise<any> {
  return request('/employees', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function updateEmployee(id: number, payload: any): Promise<any> {
  return request(`/employees/${id}`, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function createResource(payload: any): Promise<any> {
  return request('/resources', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function updateResource(id: number, payload: any): Promise<any> {
  return request(`/resources/${id}`, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function inviteUser(payload: any): Promise<any> {
  return request('/users', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function configureIntegration(payload: any): Promise<any> {
  return request('/integrations', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}
export function activateIntegration(id: number): Promise<any> {
  return request(`/integrations/${id}/activate`, {method: 'POST'});
}
export function deactivateIntegration(id: number): Promise<any> {
  return request(`/integrations/${id}/deactivate`, {method: 'POST'});
}
