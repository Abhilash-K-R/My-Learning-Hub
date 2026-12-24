# My Learning Hub — Development Progress Tracker

> **Last Updated:** 2026-12-24  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (Locked)

## Phase Status

| Phase | Status | Notes |
|---|---|---|
| Pre-Code Documentation | **Done** | All 5 baseline specs finalized |
| Phase 1: Local Initialization | **Done** | Git commit `74c1a14`; Python 3.14.5 venv; FastAPI + React/TS/Tailwind PWA |
| Phase 1b: DB Models & Migration | **Done** | Git commit `066313a`; 26 SQLAlchemy 2.x models + Alembic `0001_initial_schema` |
| Phase 1c: Live PostgreSQL Validation | **Done** | Git commit `0535be9`; PostgreSQL 17.12 installed (₹0); 18/18 tests passed as `mlh_app` |
| Phase 2: Authentication & Session Security | **Done (Mocked OIDC)** | Git commit `417518a`; 33/33 tests passed; real Google Cloud creds pending |
| Phase 3: Offline Synchronisation Engine | **Done (Backend Verified + Frontend Built)** | Git commit `4e9d2bd`; 39/39 tests passed; Dexie.js mirror + Conflict Resolver UI |
| Phase 4: Core Application APIs (All 15 Groups) | **Done** | Git commit `21248b2`; all 19 FastAPI routers wired & verified on live PG17 (`mlh_app`). 45/45 backend tests passed. |
| Phase 5: Frontend Module Integration | **Done** | Git commit `ba5e982`; all 13 UI modules connected to Dexie.js + sync engine + APIs; reusable UI primitives; `Ctrl+K` Universal Search. |
| Phase 6A: QA, Security Audit & Offline Verification | **Done** | Git commit `3e93ef3`; 48/48 backend tests (PG17), `typecheck`, PWA `build`, and 12/12 real headless Google Chrome CDP E2E + offline tests passed. |
| Phase 6B: Deployment Preparation (No Deploy) | **Done** | Git commit `bc8ca67` / `5411ba2`; `.env.production.example`, `render.yaml`, hardened CF proxy, offline restart & conflict UI verified in Chrome. |
| Phase 7: Release Readiness Audit | **Done — Ready w/ Limitations** | Git commit `bb3afa9` pushed to `origin/dev`. Independent code audit in `docs/RELEASE_AUDIT.md`. |
| Phase 8: Controlled Private Deployment (₹0) | **LIVE & VERIFIED** | **All 4 providers live at ₹0: Neon Free PG17 (`mlh_app` least privilege, 26 tables), Google Cloud OAuth (`Testing` mode, single `ALLOWED_GOOGLE_SUB`), Render Free FastAPI, Cloudflare Pages + hardened same-origin `/api/*` proxy. Live Google Sign-In & `● Synced` verified on `https://my-learning-hub-7rn.pages.dev`.** |

## Phase 4 API Groups Implemented
- **Group A:** `/api/dashboard`, `/api/resources` (+ `/progress`, `/reopen`), `/api/conversations`, `/api/accounts`
- **Group B:** `/api/tracks` (grouped soft-delete/restore), `/api/roadmap-topics` (same-track nesting, cycle check, explicit reparent purge), `/api/tasks` (+ `/complete`), `/api/projects`, `/api/links/{join_type}`
- **Group C:** `/api/focus-sessions` (`start`, `pause`, `resume`, `complete`), `/api/activity` (append-only), `/api/search` (all **11 content modules**)
- **Group D:** `/api/reminders` (`snooze`, `complete`, `once`/`retry_30m`/`daily_until_done`/`weekly`/`custom` recurrence, `/logs`, `/push-subscriptions`), `/api/weekly-reviews` (`/current` factual metrics + suggestions)
- **Group E:** `/api/recycle-bin` (restore, grouped track restore, topic reparent purge, `empty` with `confirm=true`), `/api/backup` (`export.json`, `export.csv`, `validate`, atomic topological `restore` with `merge`/`replace`)

## Phase 5 Frontend Modules & Shared UI Implemented
- **Reusable UI (`frontend/src/components/ui/`):** `Modal.tsx`, `ConfirmDialog.tsx` (supports typed confirmation), `ToastProvider.tsx`, `StatusBadge.tsx`, `ProgressBar.tsx`, `EmptyState.tsx`, `FormFields.tsx`
- **Helpers (`frontend/src/utils/format.ts`, `frontend/src/sync/offlineHelpers.ts`):** `Asia/Kolkata` date/time formatting, safe `http://`/`https://` URL validator, YouTube `?t=` resume URL builder, offline-first Dexie + `sync_outbox` CRUD & join-link wrappers
- **All 13 Functional Modules:**
  1. `DashboardPage.tsx` (live KPI strip, Continue Learning w/ resume timestamp + Focus launch, Weekly snapshot, Pending Tasks, Recent AI Chats, Upcoming Reminders, Recent Activity)
  2. `ResourcesPage.tsx` (CRUD, filters, manual progress slider, resume timestamp, complete & **Reopen**, link track/project/account)
  3. `ConversationsPage.tsx` (CRUD, platform filter pills, linked account chip, track/project links, safe external URL)
  4. `AccountsPage.tsx` (directory-only safety banner, no passwords/OTPs/codes, case-insensitive duplicate prevention, linked counts)
  5. `RoadmapsPage.tsx` (unlimited tracks, nested topic tree, same-track reparenting w/ cycle guard, grouped delete warning)
  6. `TasksPage.tsx` (filters: All/Today/Overdue/Pending/Done, inline complete, `task_links` connections)
  7. `ProjectsPage.tsx` (tech chips, GitHub/Live URLs, next dev task, linked counts)
  8. `RemindersPage.tsx` (recurrence rules, snooze +30m, complete, notification history log, browser `Notification` permission banner)
  9. `FocusModePage.tsx` (reload/offline-safe timer via `elapsed_seconds` + `active_segment_started_at`, pause/resume/complete, session notes & history)
  10. `ActivityPage.tsx` (immutable date-grouped timeline + manual study log form)
  11. `WeeklyReviewPage.tsx` (live `/api/weekly-reviews/current` factual metrics, suggested actions, reflection notes, Mark Reviewed)
  12. `UniversalSearchModal.tsx` (`Ctrl+K` / `Cmd+K` global instant search across all 11 content modules via Dexie, works offline & online)
  13. `RecycleBinPage.tsx` (restore incl. grouped track restore, permanent delete confirm, empty bin w/ typed `EMPTY`) & `BackupSettingsPage.tsx` (JSON export, CSV export, dry-run `/api/backup/validate`, merge vs. confirmed `REPLACE` restore)

## Verification Summary & Honest Limitations (Phase 5)
- **Backend pytest (`python -m pytest -v`):** **45/45 passed** (1 harmless Starlette deprecation warning) against live PostgreSQL 17.12 as `mlh_app`.
- **Frontend typecheck & PWA build:** `npm run typecheck` exit `0`; `npm run build` exit `0` (`dist/sw.js`, `dist/workbox-9c191d2f.js`, `dist/manifest.webmanifest`).
- **Vite dev proxy + PG17 smoke check:** Verified `GET /`, `GET /api/auth/me`, `GET /api/dashboard`, `GET /api/weekly-reviews/current`, `GET /api/recycle-bin`, `GET /api/backup/export.json`, `POST /api/sync/push` (confirmed CSRF Origin enforcement rejected `127.0.0.1:5173` and accepted `localhost:5173`), `GET /api/sync/pull`, and `GET /api/search?q=Proxy+Smoke` (HTTP 200, `total: 1`). Temporary smoke session/resource/review rows cleaned up afterwards (`mlh_app` correctly blocked `DELETE FROM users`).
- **Not yet verified in an interactive Chrome session:** Chrome DevTools remote debugging (`chrome://inspect/#remote-debugging`) was not active (`DevToolsActivePort` missing), so visual click-through, actual browser offline/reload/reconnect testing, and two-browser conflict testing remain open for when Chrome debugging is enabled.
- **Google OAuth:** Real Google Cloud credentials are still pending (`GOOGLE_CLIENT_ID` / `ALLOWED_GOOGLE_SUB` are `CHANGE_ME` in local `.env`).

## Phase 6A — Security Audit, Fixes, Headless Chrome E2E & ₹0 Research
- **Defects Found & Fixed:**
  1. **High — Cross-user cached IndexedDB risk on account switch (`frontend/src/App.tsx`):** Added `owner_user_id` check in `sync_meta` on login; wipes IndexedDB before sync/render if a different user ID ever signs in on the same browser profile.
  2. **High — CSV formula injection (`backend/app/api/backup.py`):** Added `_csv_safe_cell()` to neutralize cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` with a leading `'`.
  3. **Medium — Missing security headers & API caching (`backend/app/main.py`):** Added `Permissions-Policy`, `Cache-Control: no-store` on all `/api/*` routes, and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` on auth/prod API responses.
  4. **Medium — Offline-first Weekly Review & stale join links:** `WeeklyReviewPage.tsx` now mirrors reviews to Dexie and saves reflection edits through `updateLocalRecord()` (`sync_outbox`); `ResourcesPage.tsx` and `ConversationsPage.tsx` now soft-delete replaced/cleared join links when editing.
- **New Automated Test Suite (`backend/tests/test_security_and_recovery.py`):** Security headers + `no-store`, CSV formula neutralization, multi-module JSON export/validate/idempotent merge restore, invalid schema rejection, and broken internal FK rejection.
- **Regression Results:** Backend `python -m pytest -v` → **48/48 passed** (live PG17, `14.59s`); Frontend `npm run typecheck` exit `0`; PWA `npm run build` exit `0` (`dist/sw.js` generated).
- **Real Headless Google Chrome E2E (via CDP + `websockets`, 12/12 passed):** Login page render, mobile 390×844 login overflow check, authenticated Dashboard, navigation through all 13 modules, Resource creation via modal + PG17 sync, `Ctrl+K` Universal Search, Focus Mode start → pause → resume → complete, **offline** Task creation → Dexie + `sync_outbox` (`1` op), `localStorage.length === 0` + zero auth tokens in IndexedDB, reconnect draining `sync_outbox` to `0`, mobile 390×844 authenticated Dashboard overflow check, zero uncaught JS exceptions.
- **Remaining Unverified / Open Items:** Real Google Cloud OAuth credentials, interactive two-browser conflict UI walkthrough, and background Web Push (VAPID) delivery when app tabs are closed.
- **₹0 Deployment Research Summary:** Neon Free (1 GB storage, 100 CU-hr/mo, scale-to-zero after 5 min, no credit card), Render Free (750 instance hrs/mo, sleeps after 15 min idle, ~1 min cold start; **do not use Render Free Postgres since it expires in 30 days**), Cloudflare Pages Free (unlimited static bandwidth, 100k Functions req/day, 10 ms CPU/req, 500 builds/mo).

## Phase 6B — Deployment Preparation (No Deployment Yet)
- **Production Templates & Config Added:** `.env.production.example` (placeholders only, zero secrets), `render.yaml` (FastAPI Free web service blueprint, `autoDeploy: false`, no Render Postgres), `frontend/functions/api/[[path]].ts` (Option C same-origin reverse proxy stripping upstream `Set-Cookie` `Domain=` & returning JSON `503` on cold start), `frontend/public/_headers` (SPA CSP & security headers).
- **Backend Production Hardening:** Added safe catch-all `unhandled_exception_handler` in `backend/app/utils/errors.py` & wired in `backend/app/main.py` (never exposes stack traces, SQL, secrets, or PII in 500 responses).
- **Deployment & Recovery Guide:** `docs/DEPLOYMENT.md` covering Mermaid architecture diagram, provider comparison, Render Free cold-start disclaimer, Cloudflare Functions feasibility, CORS/CSRF/Cookie/OAuth review, Neon migration & backup procedures, Google OAuth setup without exposing secrets, disaster recovery playbook, and manual deployment checklist.
- **Strict Restrictions Honored:** No external accounts created, no deployment performed, no billing details entered, no real credentials committed or requested.
- **Final Pre-Deploy Hardening & Verification:**
  - Hardened `frontend/functions/api/[[path]].ts`: strict HTTP method allowlist (`405` on unsupported), `/api/` prefix + path-traversal (`..`, `//`, `\`) rejection, and exact `targetUrl.origin === allowedOrigin.origin` SSRF guard.
  - **Real Chrome offline process restart test:** Created a Task offline, terminated Chrome completely, relaunched Chrome with the same profile directory, verified Task persisted from disk IndexedDB, reconnected, and confirmed `sync_outbox` drained to `0`.
  - **Real Chrome two-client conflict UI walkthrough:** Edited a synced Resource offline in Chrome, updated the same record on PG17 as a second client, reconnected Chrome → Conflict Resolver banner & modal displayed both local and server values → clicked **Keep My Local Version** → confirmed resolved cleanly.
  - Confirmed `mlh_app` lacks `DELETE` privilege on `sync_conflicts` (`InsufficientPrivilege`) as designed.
- **Confirmed v1 remains strictly single-user (`ALLOWED_GOOGLE_SUB`).**

## Phase 8 — Live Controlled Private Deployment (₹0 / month)
- **Live Frontend URL:** `https://my-learning-hub-7rn.pages.dev` (Cloudflare Pages Free, `dev` branch, `React (Vite)`, hardened `functions/api/[[path]].ts` proxy + `_headers` CSP)
- **Live Backend URL:** `https://my-learning-hub-api.onrender.com` (Render Free Web Service, `dev` branch, `rootDir: backend`)
- **Database:** Neon Free PostgreSQL 17 (`neondb`, AWS US East 2, `0001_initial_schema` migrated via `mlh_migrator`; runtime connected strictly as `mlh_app`; `alembic_version` denied to `mlh_app`)
- **Auth:** Google Cloud OAuth (`Testing` mode, single Test User, `ALLOWED_GOOGLE_SUB` verified live)
- **Live Verification:**
  - `GET https://my-learning-hub-7rn.pages.dev/api/health` → `200 OK` (`{"status":"ok","service":"my-learning-hub"}`)
  - `GET https://my-learning-hub-7rn.pages.dev/api/health/db` → `200 OK` (`{"status":"ok","db":"connected"}`)
  - Real browser Google Sign-In → landed directly on authenticated Dashboard showing **`● Synced`** and user profile (`ABHILASH K R`).
- **Post-Launch Security Hygiene Note:** Rotate Neon `mlh_migrator` & `mlh_app` passwords quietly whenever convenient (earlier setup screenshot showed them briefly). Keep weekly Sunday JSON backups from **Backup & Settings**.

## Post-Deployment Operational Sign-Off (Baseline `a643896`)
1. **Secrets & Git history check:** Zero `.env`, `.pem`, `.key`, `.dump`, or credential files in any commit across entire Git history. Live `/api/health/db` = `200 OK` (proves `DATABASE_URL` has no placeholder) and live Google Sign-In succeeded (proves `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `ALLOWED_FRONTEND_ORIGIN`, and `ALLOWED_GOOGLE_SUB` are all configured cleanly without placeholders).
2. **Google OAuth scopes & Testing-mode expiry:** `backend/app/auth/oidc.py` requests **only** `"scope": "openid email profile"`. Per Google OAuth policy, Testing-mode 7-day expiration applies to refresh tokens for extended/sensitive scopes — not basic OpenID/email/profile sign-in. Our app issues its own 7-day (`SESSION_TTL_HOURS=168`) hashed PostgreSQL session cookie (`mlh_session`), so you simply sign in again once per week.
3. **Production backup export/restore:** Unauthenticated `/api/backup/export.json` correctly returns `401`. Because we do not hold your live production browser session cookie, perform a 30-second live test yourself inside **Backup & Settings** after adding 1 harmless sample resource: **Export JSON → Upload → Validate → Restore (Merge)**.
4. **Free-tier operating limits (₹0):**
   - **Render Free:** Sleeps after **15 min idle**; ~30–60s cold start on first wake; ephemeral filesystem.
   - **Neon Free:** **100 CU-hours/mo**, **1 GB storage/project**, **5 GB egress/mo**, scales to zero after 5 min idle.
   - **Cloudflare Pages Free:** Unlimited static bandwidth, **100,000 Functions req/day**, **10 ms CPU/req**, **500 builds/mo**.
5. **Post-deployment maintenance checklist:**
   - Rotate Neon `mlh_migrator` & `mlh_app` passwords (since an earlier SQL Editor screenshot briefly displayed them) and update `DATABASE_URL` in Render.
   - Confirm your GitHub repository visibility is set to **Private**.
   - Download a weekly JSON backup every **Sunday** from **Backup & Settings** to an encrypted local drive/folder.
   - Check Neon CU-hrs / storage usage once a month in the Neon dashboard.
   - Run `alembic upgrade head` locally via `mlh_migrator` before deploying any future schema changes (never via `mlh_app`).
