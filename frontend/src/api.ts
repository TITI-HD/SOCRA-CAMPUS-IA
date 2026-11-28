const API = '/api/v1';

export type User = { id: string; email: string; full_name: string; role: string };
export type Course = { id: string; title: string; description: string; subject: string; status: string; version: number; updated_at?: string };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

export async function api<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API}${path}`, { ...options, headers, credentials: 'same-origin' });
  const raw = await response.text();
  let data: any = null;
  try { data = raw ? JSON.parse(raw) : null; } catch { data = raw; }
  if (!response.ok) {
    const message = data?.detail || data?.message || `Erreur HTTP ${response.status}`;
    throw new ApiError(response.status, typeof message === 'string' ? message : JSON.stringify(message));
  }
  return data as T;
}

export const json = (value: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(value) });
