# My Learning Hub — Phase 7 Release Readiness Audit

> **Auditor Role:** Independent code-level review against locked `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5, `API_SPEC.md`, `UI_SPEC.md`, all 13 approved modules, security requirements, and strict **₹0** budget.  
> **Baseline Commit Audited:** `5411ba2`  
> **Date:** 2026-12-24  
> **Final Verdict:** **Ready with limitations** *(for single-user private deployment once real Google OAuth & Neon/Render/Cloudflare credentials are configured)*

---

## 1. Prioritized Findings Summary

### Critical
*None identified.* No hardcoded secrets, no tracked `.env`/key/dump files, no SQL injection vectors, no auth bypass, no open-proxy SSRF, and no data-loss sync paths found in inspected source.

### High
1. **[FIXED in Phase 7] Workbox SPA Navigation Fallback could intercept `/api/auth/login` & `/api/auth/callback`:**
   - *Where:* `frontend/vite.config.ts`
   - *Risk:* When installed as a PWA, top-level browser GET navigations to `/api/auth/login` or `/api/auth/callback` could be served cached `index.html` by Workbox's default `NavigationRoute`, breaking Google OAuth sign-in.
   - *Fix:* Added `navigateFallbackDenylist: [/^\/api\//]` in `vite.config.ts`.
2. **[OPEN — Pre-Deployment Blocker] Real Google OAuth Credentials Not Yet Configured:**
   - *Where:* Local `.env` (`GOOGLE_CLIENT_ID` / `ALLOWED_GOOGLE_SUB` are `CHANGE_ME`).
   - *Impact:* End-to-end live Google consent → callback → cookie issuance on a real HTTPS domain is **unverified** until user supplies credentials in Render/Cloudflare dashboards.
3. **[OPEN — Architecture Constraint] Render Free Cold Starts & Ephemeral FS:**
   - *Impact:* Free web service sleeps after 15 min idle (~60s wake). Offline-first Dexie protects user writes, but Render Free must **not** be treated as a dependable always-on backend.

### Medium
1. **[OPEN — Dependency Risk] 3 Moderate Build-Time npm Advisories (`glob`, `minimatch`, `workbox-build`):**
   - *Where:* Transitive dev-dependencies inside `vite-plugin-pwa`. Zero runtime browser exposure, zero critical/high advisories.
   - *Action:* Do **not** blindly run `npm audit fix --force` (risks breaking PWA plugin). Upgrade cleanly when `vite-plugin-pwa` ships a compatible minor release.
2. **[OPEN — Notification Scope] No Background Web Push (VAPID) Sender Yet:**
   - *Impact:* In-app reminders and foreground browser `Notification` API work; closed-tab Android background push requires an external scheduler/worker (deferred beyond v1 to stay strictly ₹0 and avoid always-on compute).
3. **[OPEN — Rate Limiting] No In-App Rate Limiter on `/api/auth/*`:**
   - *Action:* Rely on Cloudflare edge protection on deployment; add simple sliding-window limiting if exposed beyond personal use.

### Low
1. **[FIXED in Phase 7] `ConflictResolverModal.tsx` Accessibility:**
   - *Fix:* Added `role="dialog"`, `aria-modal="true"`, `aria-label`, backdrop dismiss, `Escape` key handler, and close-button `aria-label`.
2. **[FIXED in Phase 7] `BackupSettingsPage.tsx` File Re-Upload UX:**
   - *Fix:* Reset `e.target.value = ''` in `finally` so re-selecting a fixed JSON file with the same name always triggers validation.
3. **[INFORMATIONAL] Harmless Starlette Deprecation Warning in `pytest`:**
   - `httpx` with `starlette.testclient` emits 1 deprecation warning (tests pass 48/48).
4. **[INFORMATIONAL] `backend/requirements.txt` includes `pytest`:**
   - Safe for single-user Render Free build; can split into `requirements-dev.txt` later to trim build time slightly.

---

## 2. 13-Module Completion Matrix

| # | Module | UI Implemented | Offline-First (Dexie + Outbox) | Live API / PG17 Verified | Headless Chrome Verified |
|---|---|---|---|---|---|
| 1 | Dashboard | Yes | Reads live Dexie | Yes (`/api/dashboard`) | Yes |
| 2 | Learning Resources Manager | Yes | Yes (create/edit/delete/links) | Yes | Yes (create + sync + edit conflict) |
| 3 | AI Conversation Organizer | Yes | Yes (create/edit/delete/links) | Yes | Navigated cleanly |
| 4 | Accounts Manager (no secrets) | Yes | Yes (dup check + soft-delete) | Yes | Navigated cleanly |
| 5 | Learning Roadmap (Tracks + Topics) | Yes | Yes (nested tree + cycle guard) | Yes | Navigated cleanly |
| 6 | Daily Tasks | Yes | Yes (`task_links` + toggle) | Yes | Yes (offline create + full Chrome restart + sync) |
| 7 | Reminders & Notifications | Yes | Yes (recurrence/snooze/complete) | Yes | Navigated cleanly |
| 8 | Project Tracker | Yes | Yes (tech chips + URLs) | Yes | Navigated cleanly |
| 9 | Activity Timeline | Yes | Pull-only stream; online append | Yes | Navigated cleanly |
| 10 | Weekly Review | Yes | Cached read + offline reflection save | Yes | Navigated cleanly |
| 11 | Universal Search (`Ctrl+K`) | Yes | Instant offline search (11 modules) | Yes (`/api/search`) | Yes (`Ctrl+K` found resource) |
| 12 | Focus Mode | Yes | Reload/offline-safe timer | Yes | Yes (start → pause → resume → complete) |
| 13 | Backup, Restore & Recycle Bin | Yes | Online-only destructive actions | Yes (export/validate/merge/CSV) | Navigated cleanly |

---

## 3. Audit Verification Results

| Check | Exact Result |
|---|---|
| `git ls-files` secret scan | **0** `.env`, `.pem`, `.key`, or `.dump` files tracked |
| `backend` `python -m pytest -q` (live PG17 as `mlh_app`) | **48 passed, 1 warning in 13.81s** |
| `frontend` `npm audit` | `total=3` (`0` critical, `0` high, `3` moderate transitive build-time) |
| `frontend` `npm run typecheck` & `npm run build` | Verified post-fix (see `PROGRESS.md`) |
| Prior Phase 6A/6B headless Chrome E2E | **12/12 passed** + **offline full-restart sync** + **two-client conflict UI** |

---

## 4. Remaining Blockers Before Production Deployment
1. Configure real **Google Cloud OAuth** (`Testing` mode, single Test User, `https://<project>.pages.dev/api/auth/callback`) and set `ALLOWED_GOOGLE_SUB`.
2. Create **Neon Free** project with `mlh_migrator` + `mlh_app` roles and run `alembic upgrade head`.
3. Verify the real login → Google consent → callback → dashboard flow live through the deployed Cloudflare Pages proxy.
4. Confirm you accept **Render Free** cold starts (~60s after 15 min idle) for personal v1 use.

---

## 5. Final Release Recommendation
**Ready with limitations** for a **private, single-user, ₹0 deployment** — all core security invariants, database permissions, offline-first persistence, sync conflict resolution, and backup/recovery mechanics pass independent verification. Only live cloud OAuth/provider wiring remains, and it should be executed only when you explicitly approve deployment.
