# My Learning Hub — Development Progress Tracker

> **Last Updated:** 2026-12-23  
> **Baseline:** `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5 (Locked)

## Phase Status

| Phase | Status | Notes |
|---|---|---|
| Pre-Code Documentation | **Done** | All 5 baseline specs finalized |
| Phase 1: Local Initialization | **Done** | Git commit `74c1a14`; Python 3.14.5 venv; FastAPI + React/TS/Tailwind PWA verified |
| Phase 1b: DB Models & Migration | **Done (Offline Verified)** | 26 SQLAlchemy 2.x models + Alembic `0001_initial_schema` (907 lines PostgreSQL DDL); 7 metadata/health pytest tests pass. **Live PostgreSQL runtime tests pending** (no local PostgreSQL installed yet). |
| Phase 1c: Live PostgreSQL Validation | **Pending (Blocker: No local PG)** | Needs free local PostgreSQL 16/17 OR Neon Free dev branch |
| Phase 2: Core Learning (Mods 2–5) | Pending | Resources, Tracks, Roadmaps, Accounts, AI Conversations |
| Phase 3: Productivity (Mods 1, 6, 8, 9, 11, 12) | Pending | Tasks, Projects, Activity, Focus Mode, Universal Search |
| Phase 4: Offline Sync, Recycle Bin & Backup | Pending | Dexie.js, push/pull, K1/K2/C1/C2, tombstones, backup/restore |
| Phase 5: Reminders & Weekly Reviews | Pending | In-app/browser notifications + Sunday Weekly Review |
| Phase 6: Security Audit & ₹0 Deployment | Pending | Cloudflare Pages + Render Free (approval required) |

## Live PostgreSQL Tests Pending (Not Yet Executed)
1. All 26 tables created on live PostgreSQL
2. Composite ownership FKs reject cross-user references
3. Same-track `roadmap_topics` parent FK rejects cross-track parenting
4. Progress `CHECK (0..100)` constraints reject invalid values
5. `mlh_app` schema `USAGE` works & `CREATE`/`ALTER`/`DROP`/`TRIGGER`/`SET ROLE mlh_migrator` fail
6. `users.id` & `users.google_sub` cannot be updated by `mlh_app`, while profile updates succeed
7. Hard-delete emits `sync_tombstones` via `SECURITY DEFINER` trigger under `mlh_app`
8. Cascaded join-table deletes emit `sync_tombstones` automatically
9. Append-only `activity_logs` & `notification_logs` reject `UPDATE`/`DELETE` under `mlh_app`
10. `enforce_user_sync_seq()` assigns monotonic `sync_seq` on `INSERT` and `UPDATE`
