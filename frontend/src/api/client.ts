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
