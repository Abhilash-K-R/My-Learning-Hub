/**
 * Cloudflare Pages Function — Option C Same-Origin `/api/*` Reverse Proxy.
 *
 * Forwards requests from `https://<app>.pages.dev/api/*` to the FastAPI backend
 * specified by the server-side `BACKEND_ORIGIN` environment variable.
 *
 * Security invariants:
 * - Never exposes `BACKEND_ORIGIN` or secrets to the client bundle.
 * - Forwards only safe headers needed for auth, CSRF, sync, and OAuth.
 * - Strips upstream `Domain` attribute from `Set-Cookie` so `mlh_session` and
 *   `mlh_csrf` remain strictly scoped to the Cloudflare Pages frontend origin.
 * - Uses `redirect: 'manual'` so Google OAuth 302 redirects reach the browser intact.
 * - Returns structured JSON 503 if Render Free is cold-starting or unreachable.
 */

interface Env {
  BACKEND_ORIGIN?: string;
}

interface PagesContext {
  request: Request;
  env: Env;
}

const ALLOWED_METHODS = new Set(['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']);

const FORWARDED_REQUEST_HEADERS = [
  'accept',
  'content-type',
  'cookie',
  'origin',
  'referer',
  'user-agent',
  'x-csrf-token',
  'x-device-id',
];

function stripCookieDomain(setCookieValue: string): string {
  return setCookieValue
    .split(';')
    .filter((part) => !part.trim().toLowerCase().startsWith('domain='))
    .join('; ');
}

function jsonError(status: number, code: string, message: string): Response {
  return new Response(
    JSON.stringify({
      error: { code, message, details: [] },
    }),
    {
      status,
      headers: {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
      },
    },
  );
}

export async function onRequest(context: PagesContext): Promise<Response> {
  const { request, env } = context;
  const rawOrigin = env.BACKEND_ORIGIN?.trim().replace(/\/+$/, '');
  if (!rawOrigin) {
    return jsonError(
      503,
      'proxy_not_configured',
      'Backend proxy origin is not configured on Cloudflare Pages.',
    );
  }

  const method = request.method.toUpperCase();
  if (!ALLOWED_METHODS.has(method)) {
    return jsonError(405, 'method_not_allowed', 'HTTP method is not allowed.');
  }

  let targetUrl: URL;
  try {
    const incomingUrl = new URL(request.url);
    const pathname = incomingUrl.pathname;
    if (!pathname.startsWith('/api/') || pathname.includes('..') || pathname.includes('//') || pathname.includes('\\')) {
      return jsonError(400, 'invalid_path', 'Invalid API proxy path.');
    }
    const allowedOrigin = new URL(rawOrigin);
    if (allowedOrigin.protocol !== 'https:' && allowedOrigin.protocol !== 'http:') {
      throw new Error('Invalid protocol');
    }
    targetUrl = new URL(`${pathname}${incomingUrl.search}`, `${allowedOrigin.origin}/`);
    // Prevent open-proxy / SSRF: upstream origin must exactly match configured BACKEND_ORIGIN.
    if (targetUrl.origin !== allowedOrigin.origin) {
      return jsonError(400, 'invalid_path', 'Cross-origin proxy destination rejected.');
    }
  } catch {
    return jsonError(502, 'bad_gateway', 'Invalid upstream backend URL.');
  }

  const outboundHeaders = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const val = request.headers.get(name);
    if (val) outboundHeaders.set(name, val);
  }

  const hasBody = !['GET', 'HEAD', 'OPTIONS'].includes(method);

  let upstreamResp: Response;
  try {
    upstreamResp = await fetch(targetUrl.toString(), {
      method,
      headers: outboundHeaders,
      body: hasBody ? request.body : undefined,
      redirect: 'manual',
    });
  } catch {
    return jsonError(
      503,
      'upstream_unavailable',
      'Backend is waking up (Render Free cold start may take ~60s). Please retry shortly.',
    );
  }

  const responseHeaders = new Headers();
  for (const [key, val] of upstreamResp.headers.entries()) {
    const lower = key.toLowerCase();
    // Skip hop-by-hop headers and rewrite Set-Cookie separately.
    if (lower === 'set-cookie' || lower === 'transfer-encoding' || lower === 'connection') {
      continue;
    }
    responseHeaders.set(key, val);
  }

  // Re-emit every Set-Cookie header scoped to the Cloudflare Pages origin (no Domain=).
  const getSetCookie = (upstreamResp.headers as Headers & { getSetCookie?: () => string[] })
    .getSetCookie;
  if (typeof getSetCookie === 'function') {
    for (const cookie of getSetCookie.call(upstreamResp.headers)) {
      responseHeaders.append('Set-Cookie', stripCookieDomain(cookie));
    }
  } else {
    const single = upstreamResp.headers.get('set-cookie');
    if (single) responseHeaders.append('Set-Cookie', stripCookieDomain(single));
  }

  if (!responseHeaders.has('Cache-Control')) {
    responseHeaders.set('Cache-Control', 'no-store');
  }
  responseHeaders.set('X-Content-Type-Options', 'nosniff');

  return new Response(upstreamResp.body, {
    status: upstreamResp.status,
    statusText: upstreamResp.statusText,
    headers: responseHeaders,
  });
}
