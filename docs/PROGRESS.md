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
| Phase 4: Core Application APIs (All 15 Groups) | **Done** | **All 19 FastAPI routers wired & verified on live PG17 (`mlh_app`). 45/45 backend tests passed; frontend typecheck & PWA build passed.** |
| Phase 5: Frontend Module Integration | Pending | Connect all 13 UI modules to Dexie.js + API, build real forms & browser-test |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

## Phase 4 API Groups Implemented
- **Group A:** `/api/dashboard`, `/api/resources` (+ `/progress`, `/reopen`), `/api/conversations`, `/api/accounts`
- **Group B:** `/api/tracks` (grouped soft-delete/restore), `/api/roadmap-topics` (same-track nesting, cycle check, explicit reparent purge), `/api/tasks` (+ `/complete`), `/api/projects`, `/api/links/{join_type}`
- **Group C:** `/api/focus-sessions` (`start`, `pause`, `resume`, `complete`), `/api/activity` (append-only), `/api/search` (all **11 content modules**)
- **Group D:** `/api/reminders` (`snooze`, `complete`, `once`/`retry_30m`/`daily_until_done`/`weekly`/`custom` recurrence, `/logs`, `/push-subscriptions`), `/api/weekly-reviews` (`/current` factual metrics + suggestions)
- **Group E:** `/api/recycle-bin` (restore, grouped track restore, topic reparent purge, `empty` with `confirm=true`), `/api/backup` (`export.json`, `export.csv`, `validate`, atomic topological `restore` with `merge`/`replace`)
