# My Learning Hub — Development Progress Tracker

> **Last Updated:** 2026-12-24  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (Locked)

## Phase Status

| Phase | Status | Notes |
|---|---|---|
| Pre-Code Documentation | **Done** | All 5 baseline specs finalized |
| Phase 1: Local Initialization | **Done** | Git commit `74c1a14`; Python 3.14.5 venv; FastAPI + React/TS/Tailwind PWA verified |
| Phase 1b: DB Models & Migration | **Done** | Git commit `066313a`; 26 SQLAlchemy 2.x models + Alembic `0001_initial_schema` |
| Phase 1c: Live PostgreSQL Validation | **Done** | Local **PostgreSQL 17.12** installed (server + CLI only, ₹0); `alembic upgrade head` succeeded; **18/18 pytest tests passed** (11 live PG17 tests as least-privilege `mlh_app` + 7 metadata/health tests) |
| Phase 2: Authentication | Pending | Google OIDC PKCE, `ALLOWED_GOOGLE_SUB`, opaque sessions, `mlh_csrf` / `X-CSRF-Token` |
| Phase 3: Offline Synchronisation | Pending | `POST /api/sync/push`, `GET /api/sync/pull`, K1/K2 idempotency, C1/C2 conflict resolution, Dexie.js |
| Phase 4: Core Application APIs | Pending | Resources, tracks, roadmaps, accounts, AI chats, tasks, projects, reminders, reviews, search, backup |
| Phase 5: Frontend Integration | Pending | Connect all 13 UI modules to Dexie.js + API |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

## Phase 1c Live PostgreSQL 17.12 Test Results (`mlh_app` non-superuser role)

| # | Test | Result |
|---|---|---|
| 1 | All 26 application tables created (`alembic_version` excluded) | **PASS** |
| 2 | Composite ownership FKs reject cross-user references | **PASS** |
| 3 | Same-track `roadmap_topics` parent FK rejects cross-track parenting | **PASS** |
| 4 | Progress `CHECK (0..100)` constraints reject `-1` and `101` | **PASS** |
| 5 | Normalized partial unique index on `accounts` blocks case/space duplicates | **PASS** |
| 6 | Join table unlink → relink succeeds with UUID PKs | **PASS** |
| 7 | `mlh_app` schema `USAGE` works; `CREATE`, `DISABLE TRIGGER`, `SET ROLE mlh_migrator` blocked | **PASS** |
| 8 | `users.id`, `users.google_sub`, `users.created_at` `UPDATE` & `DELETE` blocked; profile updates succeed | **PASS** |
| 9 | `mlh_app` direct `INSERT`/`UPDATE`/`DELETE` on `sync_tombstones` blocked | **PASS** |
| 10 | Hard-delete & cascaded `project_resources` deletes emit `sync_tombstones` via `SECURITY DEFINER` | **PASS** |
| 11 | Append-only `activity_logs` & `notification_logs` block `UPDATE`/`DELETE`; owner `ON DELETE SET NULL (reminder_id)` works | **PASS** |
| 12 | `enforce_user_sync_seq()` bumps `sync_seq` on `INSERT` and raw `UPDATE`, blocks `user_id` changes | **PASS** |
| 13 | Two-connection `READ COMMITTED` pull waits on `pg_advisory_xact_lock_shared` and sees committed write | **PASS** |
| 14 | Application-level K1/K2 idempotency & C1/C2 conflict-resolution HTTP tests | **Not yet implemented** (Phase 3) |
