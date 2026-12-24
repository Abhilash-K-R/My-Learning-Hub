# My Learning Hub — Production Deployment Preparation Guide (₹0 Budget)

> **Status:** Prepared — **NOT deployed yet.** No external accounts created, no billing enabled, no real secrets stored.  
> **Target Budget:** Strictly **₹0 / month** (free tiers without mandatory credit cards).  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (locked) · Commit `3e93ef3`.

---

## 1. Deployment Architecture Diagram

Uses **Option C (Same-Origin Reverse Proxy)** so `HttpOnly`, `Secure`, `SameSite=Lax` cookies work in all modern browsers without third-party cookie blocking.

```mermaid
flowchart LR
    U["User Browser / Mobile PWA<br/>(IndexedDB + Dexie Outbox)"]
    CF["Cloudflare Pages Free<br/>React SPA + _headers"]
    FN["Cloudflare Pages Function<br/>functions/api/[[path]].ts"]
    RN["Render Free Web Service<br/>FastAPI + Uvicorn (512 MB RAM)"]
    NE["Neon Free PostgreSQL<br/>(mlh_app runtime role, SSL)"]
    GO["Google OIDC<br/>(accounts.google.com)"]

    U -- "HTTPS static assets" --> CF
    U -- "HTTPS /api/* (same-origin cookies)" --> FN
    FN -- "HTTPS forward + strip Set-Cookie Domain" --> RN
    RN -- "SSL postgresql+psycopg" --> NE
    U -- "Authorization Code + PKCE" --> GO
    RN -- "Token exchange + JWKS verify" --> GO
```

**Why this matters:**
- Frontend and `/api/*` share the **exact same origin** (`https://<your-project>.pages.dev`).
- `mlh_session` (`HttpOnly`, `Secure`, `SameSite=Lax`) and `mlh_csrf` (`Secure`, `SameSite=Lax`) belong to the Cloudflare Pages origin — never to `*.onrender.com`.
- Zero session tokens are ever placed in `localStorage` or IndexedDB.

---

## 2. Provider Comparison & Free-Tier Limitations

| Layer | Provider | Free-Tier Allocation | Credit Card? | Sleep / Expiry | Key Risk / Limitation |
|---|---|---|---|---|---|
| **Frontend + Proxy** | **Cloudflare Pages Free** | Unlimited static bandwidth, 500 builds/mo, 100,000 Functions req/day, 10 ms CPU/req | No | Always on | 1 concurrent build; proxy inherits upstream cold-start latency. |
| **Backend API** | **Render Free Web Service** | 750 instance hrs/mo, 512 MB RAM, shared CPU, ephemeral FS | No | Sleeps after **15 min idle**; **~60s cold start** | **Not an always-on production backend.** Local disk is wiped on restart. |
| **PostgreSQL** | **Neon Free** | 1 GB storage/project, 100 CU-hrs/mo, 5 GB egress, scale-to-zero | No | Suspends compute after **5 min idle** (~1–3s wake) | Writes pause if 1 GB is hit (data is kept). 6-hour restore window. |
| **Do NOT Use** | Render Free PostgreSQL | 1 GB storage | No | **Expires after 30 days** | **Permanent deletion risk** unless upgraded. Never use it. |

### Honest Assessment of Render Free
Do **not** treat Render Free as a reliable always-on production host:
1. First request after 15 minutes of inactivity stalls for ~30–60 seconds while the container spins up.
2. Any background in-process cron/reminder loop dies when the instance sleeps.
3. Because **My Learning Hub is offline-first**, normal reading/editing continues instantly via Dexie/IndexedDB while Render wakes up, and the `sync_outbox` retries safely once the backend responds.
4. If Render Free cold starts become frustrating later, the FastAPI backend is standard Python/ASGI and can move unchanged to another host (e.g., Railway, Fly.io, Koyeb, or a self-hosted home/Oracle Always Free box) with just a `DATABASE_URL` and `BACKEND_ORIGIN` change.

### Cloudflare Pages Functions Proxy Feasibility
- Our proxy ([`frontend/functions/api/[[path]].ts`](../frontend/functions/api/[[path]].ts)) only forwards headers, streams request/response bodies, strips upstream `Domain=` on `Set-Cookie`, and uses `redirect: 'manual'`.
- For a **single authorized user**, daily API volume is typically 50–500 requests/day — well under 0.5% of the **100,000 req/day** free cap.
- Cloudflare's **10 ms CPU limit** applies to *active JS CPU time*, not network I/O wait time while waiting on Render. Forwarding headers uses < 1 ms of CPU.
- **Caveat:** If Render takes longer than Cloudflare's upstream wait timeout on a very slow cold start, the proxy returns a clean JSON `503` (`upstream_unavailable`) so the frontend retries cleanly without losing any local Dexie data.

---

## 3. CORS, CSRF, Cookie, HTTPS & OAuth Review

| Control | Production Requirement | Repo Status |
|---|---|---|
| `APP_ENV` | `production` (disables `/docs`, `/redoc`, `/openapi.json`; enables HSTS & strict API CSP) | Configured in `render.yaml` & `backend/app/main.py` |
| `SESSION_COOKIE_SECURE` | `true` (cookies sent only over HTTPS) | Configured in `render.yaml` & `auth.py` |
| Cookie `Domain` | Stripped by proxy so cookies bind strictly to `https://<project>.pages.dev` | Enforced in `functions/api/[[path]].ts` |
| `ALLOWED_FRONTEND_ORIGIN` | Exact origin `https://<project>.pages.dev` (no trailing slash) | Placeholder in `.env.production.example` |
| `BACKEND_CORS_ORIGINS` | Same exact origin `https://<project>.pages.dev` | Placeholder in `.env.production.example` |
| `GOOGLE_REDIRECT_URI` | `https://<project>.pages.dev/api/auth/callback` (never the raw Render URL) | Placeholder in `.env.production.example` |
| `ALLOWED_GOOGLE_SUB` | Exact immutable Google `sub` string (single-user gate on every request) | Placeholder in `.env.production.example` |
| Static SPA CSP | `default-src 'self'`, `connect-src 'self'`, `form-action 'self' https://accounts.google.com` | Configured in `frontend/public/_headers` |
| API error handling | Catch-all 500 returns JSON `internal_error` with zero stack trace / PII / secrets | Added in `backend/app/utils/errors.py` & `main.py` |
| Vite env hygiene | Only `VITE_API_BASE_URL=/api` is public; **never** prefix secrets with `VITE_` | Enforced in `.env.production.example` |

---

## 4. Environment Variable Checklist

Copy placeholders from [`.env.production.example`](../.env.production.example) directly into each dashboard when deploying:

### Render Free Web Service (`my-learning-hub-api`)
- `APP_NAME=My Learning Hub`
- `APP_ENV=production`
- `ALLOWED_FRONTEND_ORIGIN=https://<YOUR_PROJECT>.pages.dev`
- `BACKEND_CORS_ORIGINS=https://<YOUR_PROJECT>.pages.dev`
- `DATABASE_URL=postgresql+psycopg://mlh_app:<PASS>@<NEON_HOST>/neondb?sslmode=require`
- `GOOGLE_CLIENT_ID=<CLIENT_ID>.apps.googleusercontent.com`
- `GOOGLE_CLIENT_SECRET=<CLIENT_SECRET>`
- `GOOGLE_REDIRECT_URI=https://<YOUR_PROJECT>.pages.dev/api/auth/callback`
- `ALLOWED_GOOGLE_SUB=<YOUR_IMMUTABLE_GOOGLE_SUB>`
- `SESSION_TTL_HOURS=168`
- `SESSION_COOKIE_SECURE=true`

### Cloudflare Pages Project
- `BACKEND_ORIGIN=https://<YOUR_RENDER_SERVICE>.onrender.com` *(Functions env var — server-side only)*
- `VITE_API_BASE_URL=/api` *(Build env var — public)*

### Local Admin Machine Only (Never Put on Render)
- `MIGRATION_DATABASE_URL=postgresql+psycopg://mlh_migrator:<PASS>@<NEON_HOST>/neondb?sslmode=require`

---

## 5. Google OAuth Setup (Without Exposing Secrets)

**Never paste `GOOGLE_CLIENT_SECRET` into ChatGPT, commit it to Git, or save it in `VITE_*` variables.**

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a free project (no billing account needed).
2. Go to **APIs & Services → OAuth consent screen**:
   - User Type: **External** (or Internal if using Workspace).
   - Publishing status: **Testing** (keeps it private — add ONLY your own Google email as a Test User).
   - Scopes: `openid`, `email`, `profile` only.
3. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized JavaScript origins: `https://<YOUR_PROJECT>.pages.dev` (and `http://localhost:5173` for local dev).
   - Authorized redirect URIs:
     - `https://<YOUR_PROJECT>.pages.dev/api/auth/callback`
     - `http://localhost:5173/api/auth/callback` (local dev)
4. Copy **Client ID** and **Client Secret** directly into your password manager and Render Environment Variables.
5. **Getting your immutable `ALLOWED_GOOGLE_SUB`:**
   - Do **not** guess it from your email.
   - Sign in once locally after setting `GOOGLE_CLIENT_ID`/`SECRET` (or inspect your own decoded ID token `sub` claim from Google's OAuth Playground locally), then paste that numeric string directly into `ALLOWED_GOOGLE_SUB`.
   - Keep `ALLOWED_GOOGLE_SUB` private (it is not a secret password, but never hardcode it in source control).

---

## 6. Remote PostgreSQL (Neon) Migration & Backup Procedures

### A. Initial Database Roles & Migration (Run Once from Local Admin PC)
1. Create a Neon Free project (`neondb`, Postgres 17 recommended).
2. In the Neon SQL Editor (as owner), create the two least-privilege roles (`mlh_migrator` and `mlh_app`) with strong random passwords from your password manager.
3. From your local machine (`backend/` venv), run:
   ```powershell
   $env:MIGRATION_DATABASE_URL = "postgresql+psycopg://mlh_migrator:<PASS>@<NEON_HOST>/neondb?sslmode=require"
   $env:DATABASE_URL = $env:MIGRATION_DATABASE_URL
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. Verify all 26 tables, triggers (`enforce_user_sync_seq`, `record_sync_tombstone`), and `mlh_app` grants exist before starting Render.
5. Check `GET https://<YOUR_PROJECT>.pages.dev/api/health/db` returns `{"status":"ok","db":"connected"}`.

### B. Regular Backups (Two Independent Layers)
1. **Weekly Sunday JSON Backup (In-App):** Open **Backup & Settings → Export JSON** and save the `.json` file to an encrypted local drive or private cloud folder. (Excludes sessions, Google `sub`, and push subscriptions.)
2. **Monthly PostgreSQL Logical Dump (Optional Extra Safety):**
   ```powershell
   pg_dump "postgresql://mlh_migrator:<PASS>@<NEON_HOST>/neondb?sslmode=require" -Fc -f "mlh-backup-$(Get-Date -Format yyyy-MM-dd).dump"
   ```
3. **Never delete old backups before testing a dry-run validation** in **Backup & Settings → Validate & Restore Backup**.

---

## 7. Disaster Recovery Playbook

| Scenario | Recovery Action |
|---|---|
| **Render Free sleeps / cold start timeout** | Wait ~30–60s and click the Sync Status pill to retry. Local Dexie writes are safe in `sync_outbox` and never lost. |
| **Render account/service suspended or plan changes** | Deploy `backend/` on any other free/cheap ASGI host (same Python `requirements.txt` & `DATABASE_URL`), update `BACKEND_ORIGIN` on Cloudflare Pages, and re-verify `/api/health/db`. Zero database migration needed. |
| **Neon Free hits 1 GB storage limit** | Writes pause (data is NOT deleted). Export JSON backup, empty Recycle Bin, prune unused large notes if any, or migrate `pg_dump` to another PostgreSQL 17 host (Supabase Free, local PG17, etc.) and update `DATABASE_URL`. |
| **Neon Free hits 100 CU-hrs/mo** | Wait for monthly reset (app keeps working offline via IndexedDB!) or restore latest JSON backup onto local PostgreSQL 17 until reset. |
| **Bad backend/frontend deploy** | Roll back to the previous deployment in Render / Cloudflare Pages dashboards (1 click). Never run destructive DB migrations without a fresh JSON/`pg_dump` backup first. |
| **Lost or corrupted database** | Spin up a fresh PostgreSQL 17 DB, run `alembic upgrade head`, sign in via Google OAuth, and restore your latest weekly JSON backup via **Backup & Settings → Validate & Restore (Merge / Replace)**. |
| **Compromised session / lost device** | Trigger **Sign Out All Devices** (`POST /api/auth/logout-all`) or delete rows from `user_sessions` in Neon SQL Editor, and rotate `GOOGLE_CLIENT_SECRET` if needed. |

---

## 8. Exact Manual Steps You Must Perform When Ready for Phase 6B Deploy

1. Create a **private** GitHub repository and push this codebase (verify `.env` is NOT committed).
2. Create a **Neon Free** project (no card), create `mlh_migrator` & `mlh_app`, and run `alembic upgrade head` locally.
3. Create a **Render Free** Web Service from `render.yaml` and fill in the 7 `sync: false` environment variables.
4. Create a **Cloudflare Pages** project (`root: frontend`, `build: npm run build`, `output: dist`), set `BACKEND_ORIGIN` and `VITE_API_BASE_URL=/api`.
5. Configure **Google Cloud OAuth** in **Testing** mode with your `https://<YOUR_PROJECT>.pages.dev/api/auth/callback` redirect URI.
6. Test live sign-in, sync, offline reload, Recycle Bin, and JSON export once on the deployed URL.
