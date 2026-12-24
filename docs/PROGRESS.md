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
| Phase 5: Frontend Module Integration | **Done (Built + Proxy Smoke Tested)** | **All 13 UI modules connected to Dexie.js + sync engine + APIs; reusable UI primitives; `Ctrl+K` Universal Search; 45/45 backend tests, `typecheck`, PWA `build`, and Vite proxy E2E smoke test passed. Interactive Chrome click-through pending Chrome remote debugging.** |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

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
