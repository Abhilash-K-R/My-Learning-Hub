# My Learning Hub — Development Progress Tracker

> **Last Updated:** 2026-12-24  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (Locked)

## Phase Status

| Phase | Status | Notes |
|---|---|---|
| Pre-Code Documentation | **Done** | All 5 baseline specs finalized |
| Phase 1: Local Initialization | **Done** | Git commit `74c1a14`; Python 3.14.5 venv; FastAPI + React/TS/Tailwind PWA verified |
| Phase 1b: DB Models & Migration | **Done** | Git commit `066313a`; 26 SQLAlchemy 2.x models + Alembic `0001_initial_schema` |
| Phase 1c: Live PostgreSQL Validation | **Done** | Git commit `0535be9`; PostgreSQL 17.12 installed (₹0); 18/18 tests passed as `mlh_app` |
| Phase 2: Authentication & Session Security | **Done (Mocked OIDC)** | Git commit `417518a`; 33/33 tests passed; real Google Cloud creds pending |
| Phase 3: Offline Synchronisation Engine | **Done (Backend Live-Verified + Frontend Built)** | **`POST /api/sync/push`, `GET /api/sync/pull` (`READ COMMITTED` + shared lock), `GET /api/sync/conflicts`, `POST /api/sync/conflicts/{id}/resolve` (`K1`/`K2`/`C1`/`C2`) + Dexie.js mirror + Sync Client + Conflict Resolver UI. 39/39 backend tests passed on PG17; frontend typecheck & PWA build passed.** |
| Phase 4: Core Application APIs | Pending | Resources, tracks, roadmaps, accounts, AI chats, tasks, projects, reminders, reviews, search, backup |
| Phase 5: Frontend Integration | Pending | Connect all 13 UI modules to Dexie.js + API |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

## Phase 3 Verification Notes
- **Verified on live PostgreSQL 17.12 (`backend/tests/test_sync.py`):**
  - Offline create/edit push & duplicate `K1` replay (exact cached receipt)
  - Partial batch failure (bad op rejected inside savepoint; valid op applied)
  - Soft-delete (`deleted_items` created) → restore (`deleted_items` tombstone emitted) → hard-delete (`SECURITY DEFINER` resource tombstone emitted)
  - Two-device conflict `C1`, Keep Local, Use Server, Merge Manually
  - Stale-again resolution chaining (`C1` marked `resolved` / `superseded`, new open `C2` created)
  - Duplicate `K2` replay & already-resolved `K3` response
  - Live HTTP `GET /api/sync/pull` waiting on exclusive write transaction under `READ COMMITTED`
- **Not yet browser-tested:** Real browser offline IndexedDB reload/reconnect cycle and visual Conflict Resolver UI interaction (planned after Phase 4/5 connect real module forms).
