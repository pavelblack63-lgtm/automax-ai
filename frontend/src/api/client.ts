const API_URL = import.meta.env.VITE_API_URL || '/api/v1';

export async function getHealth(): Promise<{status: string; service: string}> {
  const response = await fetch(`${API_URL}/health`);
  if (!response.ok) throw new Error(`API error: ${response.status}`);
  return response.json();
}

export async function getOrganizations(): Promise<{items: unknown[]; tenant: number}> {
  const response = await fetch(`${API_URL}/organizations`, {credentials: 'include'});
  if (!response.ok) throw new Error(`API error: ${response.status}`);
  return response.json();
}
