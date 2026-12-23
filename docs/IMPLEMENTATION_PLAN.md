# My Learning Hub — Phased Implementation Plan

> **Document Status:** Draft v1.0 (Aligned to Approved Baseline: `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5)  
> **Mode:** Documentation complete — **awaiting explicit user approval before starting Phase 1 coding**  
> **Budget Target:** Strictly ₹0  
> **Last Updated:** 2026-12-23

---

## 1. Development Rules & Checkpoints
- Work in small, verifiable steps; explain important files and decisions in plain language.
- Never claim a feature or test passed without actually running it.
- Never commit `.env`, secrets, tokens, or credentials.
- Never install global packages, start paid services, or deploy publicly without explicit user approval.
- Track completed, pending, and blocked items in `docs/PROGRESS.md` once Phase 1 starts.

---

## 2. Phase-by-Phase Roadmap (All 13 Modules in v1)

### Phase 1: Foundation & Security Verification
- **Objective:** Running full-stack skeleton, PostgreSQL schema with Draft v1.5 security hardening, Google Sign-In for single authorized user, dark app shell.
- **Tasks:**
  1. Initialize local Git repo inside `D:\anti\projects\my persnal learning` (private GitHub push only later with approval), create `.gitignore`, `.env.example`, `README.md`, `docs/PROGRESS.md`.
  2. Test Python **3.14.5** wheel compatibility inside a project-local venv (`fastapi`, `uvicorn`, `sqlalchemy`, `psycopg[binary]`, `alembic`, `pydantic`, `pyjwt`, `httpx`, `pytest`); pause & ask if Python 3.12 is needed.
  3. Set up Neon Free PostgreSQL project (re-verify free-tier terms first) with `mlh_migrator` (owner) and `mlh_app` (runtime least-privilege) roles.
  4. Implement SQLAlchemy models (all 26 tables) + Alembic migration creating tables, composite ownership FKs, same-track `roadmap_topics` FK, `enforce_user_sync_seq()` trigger, `SECURITY DEFINER` `record_sync_tombstone()` trigger, schema `USAGE`, column-level `users` grants, and `ALTER DEFAULT PRIVILEGES` hardening.
  5. Implement Google OIDC PKCE auth, `ALLOWED_GOOGLE_SUB` check, `user_sessions` (hashed token + `csrf_token_hash`), `Origin` + `X-CSRF-Token` validation, `/api/health`, `/api/auth/*`.
  6. Verify Google OAuth Testing Mode 7-day expiry UX behavior.
  7. Scaffold Vite + React + TypeScript + Tailwind dark theme (`#151922` / `#202633` / `#F59E0B` / `#303949`), responsive sidebar/mobile bottom nav, Login screen, empty Dashboard shell.
- **Mandatory Implementation Gates (from Draft v1.5 Approval):**
  - [ ] Confirm `mlh_app` cannot `SET ROLE mlh_migrator` and has no `CREATE`/`ALTER`/`DROP`/`TRIGGER`.
  - [ ] Confirm `mlh_app` has `USAGE` on schema `public` and accesses tables normally.
  - [ ] Confirm no broad table-level `UPDATE` remains on `users`; profile updates succeed while `UPDATE` on `users.id` / `users.google_sub` fails.
  - [ ] Confirm direct `INSERT`/`UPDATE`/`DELETE` on `sync_tombstones` and `UPDATE`/`DELETE` on `activity_logs`/`notification_logs` fail under `mlh_app`.
- **Exit Criteria:** You can sign in privately with Google, unauthorized accounts get `403`, CSRF tests pass, and the responsive dark Dashboard shell renders on desktop & mobile.

### Phase 2: Core Learning Management (Modules 2, 3, 4, 5)
- **Objective:** Full CRUD + hybrid many-to-many linking for Resources, AI Conversations, Accounts, Learning Tracks & Nested Roadmaps.
- **Tasks:**
  1. Backend routers & services for `resources` (resume timestamp, reopen), `conversations` (account link), `accounts` (normalized case-insensitive duplicate protection, no secret fields), `tracks` (grouped delete/restore), `roadmap_topics` (same-track nesting, cycle check, explicit reparenting on purge), and `/api/links/{join_type}`.
  2. Frontend screens & forms matching `UI_SPEC.md` Modules 2–5.
- **Testing Checkpoints:**
  - Duplicate active `(service_name, registered_email)` returns `409`; different emails or different services succeed.
  - Linking → unlinking → relinking the same pair succeeds with UUID PKs.
  - Cross-track topic parenting rejected by PostgreSQL composite FK.
  - Soft-deleting a track hides its topics together without touching linked resources/chats/projects.
  - Purging a single topic promotes its direct children to grandparent (`G` or `NULL`).

### Phase 3: Productivity & Discovery (Modules 1, 6, 8, 9, 11, 12)
- **Objective:** Daily Tasks, Project Tracker, Activity Timeline, Focus Mode, Universal Search (all 11 content modules), and live Dashboard aggregations.
- **Tasks:**
  1. Backend routers for `tasks` (+ `task_links`), `projects`, `activity` (append-only), `focus_sessions` (`elapsed_seconds` + `active_segment_started_at`), `search`, and live `dashboard`.
  2. Frontend screens matching `UI_SPEC.md` Modules 1, 6, 8, 9, 11, 12.
- **Testing Checkpoints:**
  - Benchmark Universal Search latency across all 11 modules with realistic seeded data.
  - Focus timer accuracy across reload, pause, resume, and tab close.
  - Dashboard metrics match actual active DB records.

### Phase 4: Offline-First Sync, Recycle Bin & Backup (Module 13 + Offline Engine)
- **Objective:** Full PWA offline support, Dexie.js mirror, outbox sync, `K1`/`K2` conflict resolution, tombstones, Recycle Bin, and JSON/CSV backup & restore.
- **Tasks:**
  1. Configure Vite PWA manifest + Service Worker app-shell caching.
  2. Build Dexie.js schema mirroring PostgreSQL (single UUID PKs, `sync_outbox`, `sync_conflicts` cache, `sync_meta`).
  3. Implement `POST /api/sync/push`, `GET /api/sync/pull` (**`READ COMMITTED` + `pg_advisory_xact_lock_shared`**), `GET /api/sync/conflicts`, and `POST /api/sync/conflicts/{id}/resolve` (`K2` dual write).
  4. Build Conflict Resolver UI, Sync Status pill, Offline Sign-Out distinction.
  5. Build Recycle Bin UI (30-day retention, grouped track restore, permanent purge warnings) and JSON/CSV Backup, Validation & Topological Restore.
- **Mandatory Implementation Gates (from Draft v1.5 Approval):**
  - [ ] Two-connection `pytest` test: write committing while `READ COMMITTED` pull waits on `pg_advisory_xact_lock_shared` is returned and never skipped.
  - [ ] Hard-delete & `ON DELETE CASCADE` join-row test under **`mlh_app`**: confirms `SECURITY DEFINER` trigger emits tombstones with fresh `sync_seq`.
  - [ ] Duplicate `K1` retry returns cached result (no double-write).
  - [ ] `K2` conflict resolution: success, duplicate `K2`, already-resolved (`K3`), and stale-again (`C1 → superseded`, new `C2`).
  - [ ] Offline create/edit → browser restart → reconnect sync → cross-device convergence.
  - [ ] Full JSON backup → validate → merge/replace restore round-trip preserving relationships & identity.

### Phase 5: Reminders & Weekly Reviews (Modules 7 & 10)
- **Objective:** Reliable in-app/browser reminders (Stage A), optional Android Web Push prep (Stage B), and Sunday Weekly Review.
- **Tasks:**
  1. Backend `reminders` CRUD, snooze, complete, recurrence calculator (`once`, `retry_30m`, `daily_until_done`, `weekly`, `custom` in `Asia/Kolkata`), `notification_logs`, and `weekly_reviews` deterministic generator.
  2. Frontend screens for Reminders & Sunday Weekly Review (+ backup reminder prompt).
  3. Optional Stage B: VAPID Web Push subscription storage & test.
- **Testing Checkpoints:**
  - Verify all 5 recurrence rules (including offline multi-interval jump without duplicate spam).
  - Verify missed-reminder detection on reopen.
  - Verify Weekly Review numbers match exact DB records (zero fabricated data).

### Phase 6: Integration, Security Audit & Deployment (With Approval)
- **Objective:** Production readiness, end-to-end verification, and ₹0 deployment.
- **Tasks:**
  1. Security checklist: CSP headers, `Origin` + CSRF verification, no secrets in bundle/Git, `mlh_app` least-privilege audit, HTTPS checks.
  2. Create Cloudflare Pages project (+ `functions/api/[[path]].ts` cookie-rewriting proxy) and Render Free Web Service (only after explicit user approval & re-verifying ₹0 terms!).
  3. **Test Render ~1 min cold-start latency through Cloudflare Pages Functions proxy** (confirm no `504` timeout; test fallback UX).
  4. Desktop Chrome + Android Chrome PWA install & offline/online end-to-end test.
  5. Final backup & recovery drill + update `README.md` and `docs/TESTING.md`.

---

## 3. Dependencies & User Action Required to Start Phase 1

Nothing begins until you explicitly reply approving **Phase 1**. When ready, you'll only need to confirm:
1. Approval to initialize local Git and create the `backend/` & `frontend/` scaffolds.
2. Approval to create a local Python virtual environment and run `npm install` (no global installs).
3. When we reach auth/DB wiring: create free **Neon** + **Google Cloud OAuth** credentials yourself and place them locally in `.env` (never paste secrets into chat).
