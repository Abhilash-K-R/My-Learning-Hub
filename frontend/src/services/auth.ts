export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  avatar_url: string | null;
  timezone: string;
  weekly_review_day: number;
  recycle_bin_retention_days: number;
  notification_prefs: Record<string, unknown>;
  session_expires_at: string;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function readCookie(name: string): string | null {
  const match = document.cookie
    .split('; ')
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

/**
 * Same-origin API wrapper using HttpOnly `mlh_session` cookie (never localStorage!)
 * and echoing the double-submit `mlh_csrf` cookie in `X-CSRF-Token` for mutations.
 */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase();
  const headers = new Headers(init.headers);

  if (!headers.has('Accept')) headers.set('Accept', 'application/json');
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = readCookie('mlh_csrf');
    if (csrf) headers.set('X-CSRF-Token', csrf);
  }

  const response = await fetch(`/api${path}`, {
    ...init,
    method,
    headers,
    credentials: 'same-origin',
  });

  if (!response.ok) {
    let code = 'request_failed';
    let message = 'Request failed. Please try again.';
    try {
      const body = await response.json();
      if (body?.error?.code) code = body.error.code;
      if (body?.error?.message) message = body.error.message;
    } catch {
      // Non-JSON upstream error (e.g. cold start)
    }
    throw new ApiError(response.status, code, message);
  }

  return (await response.json()) as T;
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  return apiFetch<UserProfile>('/auth/me');
}

export async function logoutOnline(): Promise<{ status: string }> {
  return apiFetch<{ status: string }>('/auth/logout', { method: 'POST' });
}

export function startGoogleSignIn(nextPath = '/'): void {
  const target = nextPath.startsWith('/') && !nextPath.startsWith('//') ? nextPath : '/';
  window.location.assign(`/api/auth/login?next=${encodeURIComponent(target)}`);
}
