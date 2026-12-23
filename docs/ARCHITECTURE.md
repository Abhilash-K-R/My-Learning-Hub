# My Learning Hub — System Architecture Specification

> **Document Status:** Draft v1.5 (Schema USAGE & Immutable Identity Protected — Awaiting Final Approval)  
> **Scope:** All 13 approved v1 modules  
> **Budget Target:** Strictly ₹0 (no paid APIs, no surprise billing, no credit-card-required services)  
> **Primary User:** Single authorized user (private)  
> **Last Updated:** 2026-12-23

---

## 1. Architecture Overview & Design Goals

**My Learning Hub** is a **local-first, cloud-synced, single-user Progressive Web App (PWA)** built to centralize learning resources, roadmaps, AI conversations, account metadata, projects, tasks, reminders, weekly reviews, focus sessions, and activity history.

### Core Architectural Principles

1. **Offline-first by default:** The browser never waits on the cloud backend to open or save your data. Every read and write happens against **IndexedDB (Dexie.js)** first; a background **Sync Engine** synchronizes changes with **FastAPI → PostgreSQL** whenever internet access is available.
2. **Strict privacy & single-user isolation:** Every backend route enforces authentication and checks Google's stable subject identifier (`sub`) against an environment allowlist (`ALLOWED_GOOGLE_SUB`). Every private table row is scoped by `user_id` and enforced by both **database composite foreign keys** and **service-layer checks**.
3. **Zero-budget portability:** Standard open-source stack (React, TypeScript, Tailwind CSS, FastAPI, SQLAlchemy, PostgreSQL) with no proprietary vendor lock-in. Any hosting provider can be swapped by changing environment variables and deployment config.
4. **Hybrid organization:** Entities can exist independently or connect through explicit many-to-many join tables (UUID PKs + partial unique indexes) without duplicating records or causing destructive cascades when a track or account is deleted.
5. **Simplicity & maintainability:** Avoid microservices, message brokers, Redis, or external AI APIs in v1. One frontend SPA/PWA, one FastAPI monolith, one PostgreSQL database.

### High-Level System Diagram

```mermaid
flowchart TB
    subgraph Client["User Device (Desktop Browser / Android PWA)"]
        UI["React + TypeScript + Tailwind CSS (Dark Theme)"]
        SW["Service Worker (Workbox / Vite PWA)\nApp Shell Cache + Web Push"]
        DEX["IndexedDB via Dexie.js\nLocal Mirror + Outbox + Conflicts"]
        SYNC["Client Sync Engine\nBatch Push / Delta Pull / Retry"]
        UI <--> DEX
        UI --> SYNC
        SYNC <--> DEX
        UI <--> SW
    end

    subgraph Edge["Cloudflare Pages (HTTPS - Free Tier)"]
        STATIC["Static PWA Assets\n(HTML/JS/CSS/Icons)"]
        PROXY["Pages Functions Proxy\n/api/* -> Backend (Same-Origin)"]
    end

    subgraph Backend["Render Web Service (Python + FastAPI - Free Tier)"]
        AUTH["Auth, CSRF & Session Guard\n(Google OIDC + Single-User Allowlist)"]
        API["REST API Layer\n(15 Logical Router Groups)"]
        SVC["Service Layer\n(Business Logic, Backup, Soft Delete)"]
        SSYNC["Sync Engine Endpoint\n(Advisory Lock + Idempotency + Tombstones)"]
        ORM["SQLAlchemy 2.x + Alembic"]
        AUTH --> API
        API --> SVC
        API --> SSYNC
        SVC --> ORM
        SSYNC --> ORM
    end

    subgraph DB["Neon Serverless PostgreSQL (Free Tier)"]
        PG["PostgreSQL Database (26 Tables)\n(UUID PKs, Composite FKs, UTC, Tombstones)"]
    end

    subgraph External["External Identity Provider (Free)"]
        GOOGLE["Google OAuth 2.0 / OpenID Connect"]
    end

    Client -->|"HTTPS"| STATIC
    Client -->|"HTTPS /api/*"| PROXY
    PROXY -->|"HTTPS (sanitized headers)"| AUTH
    AUTH <-->|"Verify ID Token / Exchange Code"| GOOGLE
    ORM <-->|"TLS (DATABASE_URL)"| PG
```

---

## 2. Project Directory Structure

```text
my-learning-hub/
├── frontend/
│   ├── public/                     # PWA icons, manifest assets, offline fallback
│   ├── src/
│   │   ├── components/             # Reusable UI primitives (Card, Modal, Badge, ProgressBar, SyncPill)
│   │   ├── layouts/                # Desktop Sidebar + Mobile Bottom/Drawer Navigation shell
│   │   ├── pages/                  # Route-level pages for the 13 modules
│   │   ├── features/               # Domain slices (resources, tracks, conversations, accounts, etc.)
│   │   ├── services/               # REST API client (with CSRF header), auth client, backup helpers
│   │   ├── database/               # Dexie.js schema, migrations, local repositories
│   │   ├── sync/                   # Outbox queue, delta puller, retry backoff, conflict resolver
│   │   ├── hooks/                  # useOnlineStatus, useSyncStatus, useFocusTimer, etc.
│   │   ├── styles/                 # Tailwind config, CSS variables for dark theme palette
│   │   └── utils/                  # Date/timezone formatting (UTC <-> Asia/Kolkata), URL checks
│   ├── tests/                      # Unit/component tests (Vitest)
│   └── package.json
├── functions/                      # Cloudflare Pages Functions same-origin proxy
│   └── api/
│       └── [[path]].ts             # Proxies /api/* to Render backend with strict cookie rewriting
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app factory, CORS, security headers, router registration
│   │   ├── config.py               # Pydantic BaseSettings reading environment variables
│   │   ├── auth/                   # Google OIDC verification, opaque sessions, CSRF & allowlist deps
│   │   ├── database/               # Engine, SessionLocal, Base metadata, advisory-lock seq helper
│   │   ├── models/                 # SQLAlchemy 2.x ORM models matching docs/DATABASE.md (26 tables)
│   │   ├── schemas/                # Pydantic v2 request/response DTOs
│   │   ├── api/                    # FastAPI routers grouped into 15 logical modules
│   │   ├── services/               # Domain logic (deletion groups, reparenting, review, backup)
│   │   ├── sync/                   # Idempotency processor, version check, conflict & tombstone feed
│   │   └── utils/                  # Timezone utilities, URL validation, safe logging
│   ├── migrations/                 # Alembic migration scripts (PostgreSQL-only target)
│   ├── tests/                      # pytest suites (auth, CSRF, ownership, sync, concurrency, backup)
│   └── requirements.txt
├── docs/
│   ├── ARCHITECTURE.md             # This file
│   ├── DATABASE.md                 # Complete ER diagram, 26-table schema, constraints, deletion rules
│   ├── API.md                      # REST API contract (next deliverable after approval)
│   ├── SRS.md                      # Software Requirements Specification (upcoming)
│   ├── UI_SPEC.md                  # Screen-by-screen dark theme UX spec (upcoming)
│   ├── TESTING.md                  # Verification & security checklist (upcoming)
│   └── PROGRESS.md                 # Completed / pending / blocked tracker
├── .env.example                    # Safe placeholder keys (never real secrets)
├── .gitignore                      # Ignores .env, venv, node_modules, local DB/backups, caches
└── README.md
```

---

## 3. Frontend & Backend Architecture

### 3.1 Frontend Architecture (React + TypeScript + Tailwind CSS PWA)

- **UI Framework:** React with TypeScript (strict mode) bundled by **Vite** for fast local builds and clean static output for Cloudflare Pages.
- **Styling:** Tailwind CSS with semantic design tokens matching the approved dark palette:
  - Background: `#151922`
  - Surface / Cards: `#202633`
  - Accent / Primary Action: `#F59E0B` (amber)
  - Borders / Dividers: `#303949`
  - Text contrast maintained at WCAG AA (≥ 4.5:1 for normal text).
- **Navigation Shell:**
  - Desktop (≥ 1024 px): Fixed collapsible left sidebar grouped logically (Overview, Learning, Productivity, Tools, System) + compact top bar (Universal Search shortcut, Quick Add, Sync Status pill, Offline indicator).
  - Mobile / Android (< 1024 px): Clean top bar + bottom navigation bar for primary views (Dashboard, Resources, Tasks, Focus, More) and a slide-over drawer for secondary modules.
- **State Strategy:**
  - **Server/Data State:** **IndexedDB via Dexie.js** with `useLiveQuery` (`dexie-react-hooks`). Any local write or sync pull updates visible UI reactively—no heavy Redux boilerplate needed.
  - **UI State:** Lightweight React state/Context (sidebar open, active modal, filters).
- **Timezone Handling:**
  - All timestamps stored and transmitted in **UTC ISO-8601** (`2026-12-23T16:30:00Z`).
  - Displayed in **`Asia/Kolkata` (IST, UTC+05:30)** using standard browser `Intl.DateTimeFormat`.
- **All 13 Modules Mapped:**
  1. Dashboard (`/`), 2. Learning Resources (`/resources`), 3. AI Conversations (`/conversations`), 4. Accounts (`/accounts`), 5. Learning Roadmap (`/roadmaps`), 6. Daily Tasks (`/tasks`), 7. Reminders (`/reminders`), 8. Projects (`/projects`), 9. Activity Timeline (`/activity`), 10. Weekly Review (`/reviews`), 11. Universal Search (global modal + `Ctrl/Cmd+K` and `/search`), 12. Focus Mode (`/focus`), 13. Backup, Restore & Recycle Bin (`/settings/backup` & `/recycle-bin`).

### 3.2 Backend Architecture (Python + FastAPI)

- **Framework:** FastAPI with strict Pydantic v2 validation; OpenAPI/Swagger UI disabled or auth-protected in production.
- **Layered Separation:**
  - **API Routers (`app/api/`):** Thin HTTP layer (request parsing, auth/CSRF dependency, status codes, DTO serialization).
  - **Services (`app/services/`):** Business logic (deletion groups, topic reparenting, cycle checks, Weekly Review metrics, backup validation & topological restore).
  - **Sync Engine (`app/sync/`):** Mandatory advisory-lock transaction wrapper, idempotency check, version conflict detection, and tombstone delta feed.
  - **Data Access (`app/models/` + `app/database/`):** SQLAlchemy 2.x ORM with explicit `user_id` filtering **and** database-level composite ownership foreign keys.
- **Database-Enforced Sequence & Advisory Lock (Cannot Be Bypassed on INSERT *or* UPDATE):**
  Removing `DEFAULT nextval(...)` only stops missing `INSERT` values—it would **not** stop an `UPDATE` from leaving `sync_seq` unchanged. Therefore, enforcement lives **inside PostgreSQL triggers** (`enforce_user_sync_seq()`):
  ```sql
  CREATE OR REPLACE FUNCTION enforce_user_sync_seq()
  RETURNS TRIGGER AS $$
  BEGIN
    IF TG_OP = 'UPDATE' AND NEW.user_id IS DISTINCT FROM OLD.user_id THEN
      RAISE EXCEPTION 'Changing user_id on synced rows is forbidden';
    END IF;
    -- Always serialize per user inside the active transaction BEFORE allocating sync_seq
    PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 0));
    NEW.sync_seq := nextval('global_sync_seq');
    RETURN NEW;
  END;
  $$ LANGUAGE plpgsql;
  ```
  - Attached as **`BEFORE INSERT OR UPDATE`** on every mutable domain table, every join table, and `deleted_items`.
  - Attached as **`BEFORE INSERT`** on immutable append-only streams (`activity_logs`, `notification_logs`) and `sync_tombstones`.
  - Every mutation path—ORM, raw SQL, service logic, soft-delete, restore, reparenting, join/unlink, purge tombstone, and backup restore—automatically acquires the per-user advisory lock and gets a strictly ordered `sync_seq`. It **cannot** be bypassed by forgetting a Python helper call.
- **Database-Enforced Hard-Delete Tombstones (`record_sync_tombstone()`):**
  - Attached as **`AFTER DELETE`** on all 10 mutable entity tables, all 7 join tables, and `deleted_items` so **every hard delete—including `ON DELETE CASCADE` deletes of join rows—automatically emits a tombstone in the same transaction**.
  - Declared **`SECURITY DEFINER`**, owned by **`mlh_migrator`**, with a **fixed safe `search_path` (`pg_catalog, public`)** and schema-qualified references so it continues to insert tombstones even though `mlh_app` has **zero `INSERT`/`UPDATE`/`DELETE` rights on `sync_tombstones`**.
  - Application code **never** manually inserts into `sync_tombstones` (prevents duplicate tombstones).
  - Full trigger SQL, explicit schema `USAGE` vs `CREATE` privileges, column-level `users` immutability (`users.id`, `users.google_sub`), and the **explicit least-privilege table-by-table grant matrix** for `mlh_app` vs. `mlh_migrator` (no `SET ROLE`, no `ALTER`/`DROP`/`TRIGGER`, append-only logs) are defined in `docs/DATABASE.md` §1.
- **Logical Router Groups (15 groups):**
  1. `auth` — Google OIDC login/callback, CSRF token, session info, logout
  2. `dashboard` — Aggregated overview metrics & Continue Learning
  3. `resources` — Learning Resources CRUD + resume point + reopen
  4. `conversations` — AI Conversations CRUD + account linking
  5. `accounts` — Accounts directory CRUD (strictly no secret fields)
  6. `tracks` — Learning Tracks CRUD + grouped delete/restore + linked entities
  7. `roadmap_topics` — Nested topics/subtopics CRUD + reorder + cycle check + safe reparent purge
  8. `tasks` — Daily Tasks CRUD + multi-entity links (`task_links`)
  9. `reminders` — Reminders CRUD, snooze, complete, missed evaluation, logs
  10. `projects` — Projects CRUD + linked entities
  11. `activity` — Append-only Activity Timeline stream
  12. `search` — Universal cross-module search (all 11 content modules)
  13. `weekly_reviews` — Sunday review generation & saved reflection notes
  14. `sync` — `POST /sync/push`, `GET /sync/pull`, conflict resolution endpoints
  15. `backup` — JSON full export/validate/restore, CSV export, Recycle Bin restore/purge
  *(Plus `focus_sessions` under `/focus-sessions` and cold-start friendly `/health`.)*
- **Input Validation & Output Safety:**
  - URL fields accept **only `http://` or `https://`** schemes (blocks `javascript:` / `data:` URLs).
  - Never render user-supplied text with `dangerouslySetInnerHTML`; treat all notes/titles as plain text (or sanitize strictly if markdown rendering is ever added later).
  - Progress values constrained to integers `0–100` in both Pydantic and PostgreSQL `CHECK`.
  - Parameterized SQLAlchemy queries everywhere (no raw string interpolation).

### 3.3 Focus Mode Elapsed-Time Preservation (Module 12)
To preserve exact focus time across page reloads, pauses, tab closes, and offline use:
- Track `elapsed_seconds` (accumulated active seconds from completed segments) **and** `active_segment_started_at` (UTC timestamp of the current running segment, `NULL` when paused/completed).
- Displayed timer = `elapsed_seconds + (now() - active_segment_started_at)` while `status == 'running'`, or `elapsed_seconds` while `paused`/`completed`.
- Pausing atomically adds `(now() - active_segment_started_at)` to `elapsed_seconds`, clears `active_segment_started_at = NULL`, and persists immediately to IndexedDB (and queues sync).

---

## 4. Authentication, CSRF, Proxy & Security Specification

### 4.1 Single-User Authorization Flow
1. User clicks **Sign in with Google**.
2. Frontend starts Google OAuth 2.0 **Authorization Code flow with PKCE** using a server-issued `state` parameter stored in a short-lived `HttpOnly` cookie to prevent login CSRF.
3. Redirect URI points to the **frontend origin** (`https://<app>.pages.dev/api/auth/callback` in production, `http://localhost:<port>/api/auth/callback` in dev).
4. Backend exchanges the authorization code with Google server-to-server and cryptographically verifies the Google **ID Token**:
   - Signature matches Google's current public JWKS keys.
   - `iss` is `https://accounts.google.com` or `accounts.google.com`.
   - `aud` matches `GOOGLE_CLIENT_ID`.
   - `exp` is in the future.
   - `email_verified` is `true`.
5. Backend checks `sub == ALLOWED_GOOGLE_SUB`:
   - If mismatch → reject immediately with **`403 Forbidden`**, create no user row, create no session.
   - If match → upsert single `users` record, create opaque 256-bit random session token, store **only its SHA-256 hash** in `user_sessions`, and issue session + CSRF cookies.

### 4.2 Session Strategy Comparison (Cloudflare Pages + Render)

| Option | Third-Party Cookie Risk | XSS / CSRF Profile | Free-Tier Practicality | Verdict |
|---|---|---|---|---|
| **A: Direct Cross-Site Cookie** (`pages.dev` → `onrender.com`, `SameSite=None`) | **HIGH** — dropped/blocked by Safari ITP, Brave, Firefox ETP, strict mobile browsers. | Lower token-theft risk, requires CORS + CSRF tokens. | Unreliable across browsers. | **Not Recommended** |
| **B: Bearer JWT in `localStorage`** | **NONE** | **Higher risk** — any malicious JS can read the token directly from `localStorage`. | Simple. | **Fallback Only** |
| **C: Same-Origin Reverse Proxy (`functions/api/[[path]].ts`) + Opaque `HttpOnly` Cookie** | **NONE** — browser sees first-party same-origin `/api/*` requests everywhere. | **Lowest token-theft risk** (reduces session-token theft through JavaScript) when paired with CSP + CSRF token + `Origin` check. | Free (Cloudflare Functions shares the 100,000 req/day Workers Free quota). | **Provisionally Approved (Verify in Phase 1/6)** |

> **Important Security Honesty:** `HttpOnly` **reduces session-token theft through JavaScript**—it is **not "XSS-proof"**. If malicious JavaScript ever ran inside the app origin, it could still issue authenticated requests using the browser's active session. Therefore, Option C is paired with:
> 1. Strict **Content Security Policy (CSP)** (`default-src 'self'`, strict `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `connect-src 'self'`).
> 2. Zero unsafe HTML rendering (`dangerouslySetInnerHTML` forbidden).
> 3. Strict input validation & output escaping (React default escaping + `http:`/`https:` URL check).
> 4. Real **CSRF protection** (see §4.3).
> 5. State-changing operations **never** use `GET`.

### 4.3 CSRF Protection Mechanism
`X-Requested-With` alone is **not** a double-submit CSRF token and is not relied on as our primary defense. Every state-changing request (`POST`, `PUT`, `PATCH`, `DELETE`) requires **all three**:
1. **`SameSite=Lax` cookie** on the session cookie (browser blocks cross-site POST cookie attachment).
2. **`Origin` header validation** on the FastAPI backend (must exactly match `ALLOWED_FRONTEND_ORIGIN`; falls back to `Referer` origin check if `Origin` is absent; rejects missing/mismatched origins with `403`).
3. **Per-session Double-Submit CSRF Token:** On login, backend generates a CSPRNG 256-bit `csrf_token`, sets a non-`HttpOnly` `mlh_csrf` cookie (`SameSite=Lax; Secure; Path=/`), and stores `csrf_token_hash` (SHA-256) in `user_sessions`. The frontend reads `mlh_csrf` and sends it in the **`X-CSRF-Token`** header. The backend verifies `hmac.compare_digest(sha256(header), session.csrf_token_hash)` on every mutating request.

### 4.4 Exact Cloudflare Pages Functions Proxy Specification (`functions/api/[[path]].ts`)

| Concern | Required Behavior |
|---|---|
| **Path & Query Forwarding** | Rewrite `https://<app>.pages.dev/api/<rest>?<query>` → `https://<api>.onrender.com/api/<rest>?<query>`, preserving exact path and query string. |
| **Allowed Methods & Body** | Forward `GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`. Stream/forward request body untouched for non-`GET`/`HEAD` requests, preserving `Content-Type` and `Content-Length`. |
| **Request Headers** | Forward `Cookie`, `Accept`, `Content-Type`, `X-CSRF-Token`, `X-Device-Id`, `Origin`, `User-Agent`. Set `X-Forwarded-Host` and `X-Forwarded-Proto: https`. Do **not** blindly forward hop-by-hop headers (`Host`, `Connection`, `Keep-Alive`, `Transfer-Encoding`). |
| **`Set-Cookie` Rewriting** | On responses from Render, inspect every `Set-Cookie` header via `headers.getSetCookie()`: **strip any `Domain=...` attribute** so the cookie is strictly host-only for the **frontend origin** (`<app>.pages.dev`), enforce `Path=/`, enforce `Secure` (in production), and preserve `HttpOnly` (on `mlh_session`) and `SameSite=Lax`. |
| **OAuth Redirects** | Configure Google Cloud Console Authorized Redirect URI to `https://<app>.pages.dev/api/auth/callback`. Proxy forwards `302/303` redirects without auto-following (`redirect: 'manual'`) so `Set-Cookie` headers and `Location` reach the browser intact. |
| **Upstream Errors & Cold-Start Timeouts** | Wrap upstream `fetch` with a clear error handler: if Render fails to respond or returns a non-JSON gateway error (`502`/`503`/`504`), return structured JSON `{ "error": "upstream_unavailable", "detail": "Backend is waking up or temporarily unavailable. Your local data is safe." }` with the appropriate `502`/`503`/`504` status (never expose internal stack traces or Render secrets). |
| **Backend Independent Validation** | FastAPI **never** blindly trusts the proxy; it independently validates session cookie hash, expiry, `ALLOWED_GOOGLE_SUB`, `Origin`, and `X-CSRF-Token` on every protected request. |

*(Phase 1/6 verification gate: test real Render 30–60 s cold starts through Cloudflare Pages Functions to confirm whether Cloudflare completes the wake-up without timing out.)*

### 4.5 Offline Access, Session Expiry & Offline Sign-Out

- **Initial Sign-In:** Requires internet access.
- **Offline Usage After Sign-In:** Read, create, edit, soft-delete, and search work offline against IndexedDB.
- **Session Expiry While Offline:** Never blocks access to unsynced local changes. On `401 Unauthorized`, the Sync Engine pauses (outbox intact!) and prompts *"Session expired — sign in again to sync pending changes"*.
- **Distinction Between Local Logout & Confirmed Server Revocation:**
  - **Online Sign-Out:** Frontend calls `POST /api/auth/logout`. Once the backend confirms the `user_sessions` row is deleted and clears cookies, the client wipes IndexedDB and shows *"Signed out & server session revoked"*.
  - **Offline Sign-Out (if user chooses "Sign Out & Clear Local Data" while offline):**
    1. Immediately clears **local** auth state and wipes IndexedDB on that device (protecting privacy on a shared device immediately).
    2. Clearly informs the user: *"Local data cleared on this device. Because you are offline, server-side session revocation could not be confirmed right now — the session will expire automatically at `<expires_at>`, or sign in again online to revoke all sessions."*
    3. Never falsely claims server revocation succeeded while offline.
- **Optional Local App Lock (Future Enhancement):** Users on shared devices can optionally enable a local PIN/WebAuthn screen lock when reopening cached offline data (deferred past initial v1 core).

### 4.6 Security & Privacy Reminders
- Zero secrets in frontend bundles or Git.
- Accounts Manager strictly prohibits passwords, OTPs, recovery codes, or session cookies.
- No personal records sent to ChatGPT, Gemini, Claude, or external AI APIs.
- Structured logs redact `Cookie`, `Set-Cookie`, `X-CSRF-Token`, `Authorization`, and personal notes.
- Browser storage notice: clearing browser site data permanently deletes **unsynced** offline changes.

---

## 5. Offline-First Sync Architecture & Data Models

### 5.1 Three Explicit Sync Models (No Ambiguity)

| Model | Tables | Direction | Versioning / Conflicts |
|---|---|---|---|
| **A. Mutable Synced Entities & Join Tables** | `accounts`, `learning_tracks`, `roadmap_topics`, `learning_resources`, `ai_conversations`, `projects`, `tasks`, `reminders`, `weekly_reviews`, `focus_sessions` + all 7 join tables (`track_resources`, `track_conversations`, `track_projects`, `project_resources`, `project_conversations`, `resource_accounts`, `task_links`) | Bidirectional (`push` + `pull`) | `version` integer optimistic lock + trigger-enforced `sync_seq` + `deleted_at` soft delete + conflict resolution |
| **B. Server-Managed Pull-Only Streams & Indexes** | `activity_logs`, `notification_logs` (immutable append-only event streams); `deleted_items` (server-managed Recycle Bin index — clients push soft-delete/restore on the **target entity**, never directly to `deleted_items`) | Server → client (`pull`-only via `sync_seq`; `deleted_items` removals propagate via `sync_tombstones`) | **No `version`, no client `update`/`delete`, no conflicts.** On `deleted_items`, `deleted_at` records when the *target* entered the Recycle Bin—it is **not** a soft-delete flag on the index row. |
| **C. Conflict & Internal Tables** | **Server-only (never mirrored in Dexie):** `user_sessions`, `push_subscriptions`, `sync_operations`, `sync_tombstones`. **Local projection cache:** `sync_conflicts` (Dexie caches server conflict records keyed by the **server `conflict_id` UUID** so the user can review conflicts offline; resolved exclusively via `POST /api/sync/conflicts/{conflict_id}/resolve`). `users` profile is read-only pulled. | `sync_conflicts` pulled/returned from push; resolved online | Managed explicitly via dedicated resolution endpoint (§5.6) |

### 5.2 Offline Write → Push → Pull Lifecycle

```text
1. User clicks Save/Delete/Link
   └── Atomic Dexie transaction:
       ├── Save FULL validated record payload to local entity store (sync_status = 'pending')
       └── Append operation to `sync_outbox` with new UUID `idempotency_key`,
           `base_version` (last known server version, null for create), and FULL payload
2. UI updates instantly (zero spinner)
3. Sync Engine triggers (online event / focus / manual "Sync Now" / debounced after save)
4. PUSH (`POST /api/sync/push`, up to 50 ops oldest-first):
   └── For each op inside a DB transaction (with per-user advisory lock!):
       ├── Already in `sync_operations` (same user_id + idempotency_key)? -> Return cached result
       ├── Version mismatch? -> Insert `sync_conflicts`, return status='conflict'
       └── Valid? -> Apply op, increment `version`, trigger `enforce_user_sync_seq()` locks+sets `sync_seq`,
                     write `sync_operations` receipt, return status='applied'
5. Client processes push results:
   ├── 'applied'  -> Update local `version`, set sync_status='synced', delete outbox item
   ├── 'conflict' -> Save local+server payloads in `sync_conflicts`, mark record 'conflict'
   └── 'failed'   -> Keep in outbox, increment attempt_count, exponential backoff (if transient)
6. PULL (`GET /api/sync/pull?cursor=<last_pull_cursor>&limit=200`):
   └── Server captures `high_water_seq` under snapshot (all committed rows <= high_water_seq)
       and returns:
       - `changes[]` (mutable rows + append-only stream rows with `sync_seq > cursor`)
       - `tombstones[]` (permanent purges from `sync_tombstones` with `sync_seq > cursor`)
       - `next_cursor` (max seq included in this page)
       - `has_more` (boolean — loop immediately while true!)
   └── Client applies ALL `changes[]` and `tombstones[]` atomically in IndexedDB FIRST
       (skipping overwrite of any local record that still has a pending/conflict outbox op),
       and ONLY THEN advances `sync_meta.last_pull_cursor = next_cursor`.
```

### 5.3 Mutation Payload Shape (Full Record vs. Partial Patch)
**Decision for v1: Full Record Payload.** Every `create` and `update` outbox operation contains the complete normalized record fields (excluding server-managed `sync_seq` and `updated_at`).
- *Why:* Makes idempotency checks, conflict diff previews, validation, and replay order drastically simpler and less error-prone than merging partial patches across offline devices.

### 5.4 Exact Safe Pull Cursor & High-Water Algorithm
**Never use PostgreSQL sequence `last_value` as a committed high-water mark.** Sequence values are allocated before commit and do not indicate visibility.

Inside `GET /api/sync/pull?cursor=<C>&limit=<L>`:
1. Open a read transaction with **explicit PostgreSQL `READ COMMITTED` isolation** (`SET TRANSACTION ISOLATION LEVEL READ COMMITTED` — required so each statement after the lock acquires a fresh snapshot; **do NOT use `REPEATABLE READ`**, which could freeze an older snapshot before the shared lock finishes waiting!).
2. Acquire a **shared** per-user transaction-scoped advisory lock **before** executing the changes/tombstones query, and **hold it until the query finishes and the transaction commits**:
   ```sql
   SELECT pg_advisory_xact_lock_shared(hashtextextended(:user_id::text, 0));
   ```
   - Multiple pulls for the user can run concurrently (shared lock).
   - Because every write acquires the **exclusive** `pg_advisory_xact_lock` inside `enforce_user_sync_seq()`, the pull waits (typically milliseconds) until any in-flight write transaction for that user finishes committing or rolling back.
   - Because isolation is **`READ COMMITTED`**, the very next `SELECT` after acquiring the shared lock gets a **fresh snapshot** where **zero uncommitted writes exist for that user** and every committed row/tombstone is 100% visible.
3. Query the ordered union of all synced tables (`changes[]`) + `sync_tombstones` (`tombstones[]`) with:
   ```sql
   WHERE user_id = :user_id AND sync_seq > :cursor
   ORDER BY sync_seq ASC
   LIMIT :limit + 1   -- default limit = 200, max = 500
   ```
4. Compute `has_more` and `next_cursor` **strictly from returned rows** (never `last_value`):
   - If `rows.length > limit`: set `has_more = true`, truncate to `limit` rows, set `next_cursor = rows[limit - 1].sync_seq`.
   - Else if `rows.length > 0`: set `has_more = false`, set `next_cursor = rows[rows.length - 1].sync_seq`.
   - Else: set `has_more = false`, keep `next_cursor = cursor`.
5. Commit/release the shared lock and return `{ changes, tombstones, next_cursor, has_more }`.
6. Client writes **all** `changes[]` and `tombstones[]` into IndexedDB in **one atomic Dexie transaction** (skipping overwrite of any local record that still has a pending/conflict outbox op), and **only then** saves `sync_meta.last_pull_cursor = next_cursor`.

#### Concurrent-Write Proof Scenario (No Skipped Events)
1. Phone A starts `UPDATE learning_resources` → trigger `enforce_user_sync_seq()` acquires **exclusive** advisory lock for `user_id` and assigns `sync_seq = 500`. Transaction is still open (uncommitted).
2. Laptop B calls `GET /api/sync/pull?cursor=499` → opens `READ COMMITTED` transaction, calls `pg_advisory_xact_lock_shared`, and **blocks** cleanly until Phone A commits.
3. Phone A commits → exclusive lock releases; row `sync_seq = 500` is now durably visible.
4. Laptop B immediately acquires the shared lock and runs its query with a **fresh `READ COMMITTED` snapshot** for `sync_seq > 499`, **receives `sync_seq = 500`**, and advances `next_cursor = 500`.
5. **Result:** It is impossible for Laptop B to advance past `500` without receiving `500`. *(Mandatory Phase 4 two-connection pytest test: verify a write committing while the pull waits for the shared lock — **not yet executed**, as no code or DB exists yet.)*

### 5.5 Delete, Restore & Purge Cross-Device Rules
- **Soft Delete:** Updates `deleted_at = now()`, increments `version`, assigns new `sync_seq`. Other devices receive the row in `changes[]` with `deleted_at != null` and move it to local Recycle Bin view.
- **Restore:** Clears `deleted_at = null`, increments `version`, assigns new `sync_seq`. Other devices restore it in-place by UUID (no duplicate).
- **Restore → Delete Again:** Supported naturally—each transition increments `version` and `sync_seq`; `deleted_items` is upserted on `(user_id, entity_type, entity_id)`.
- **Permanent Purge:** Hard-deletes the record (after any required reparenting) and removes its `deleted_items` row. The PostgreSQL **`AFTER DELETE` trigger `record_sync_tombstone()`** automatically writes `sync_tombstones` rows for the record, its `deleted_items` entry, and any cascaded join rows—all in the **same transaction** with fresh advisory-locked `sync_seq` values (app code never manually inserts tombstones). Other devices receive `{ entity_type, entity_id, sync_seq }` in `tombstones[]` and hard-delete their local cached copy (warning if the device had an unsynced local edit to that purged record).

### 5.6 Conflict Detection, Idempotent Resolution & Retry Policy

- **Conflict detection:** `create` with conflicting existing ID, `update`/`delete` where `server.version != client.base_version`, `restore` where record was already permanently purged.
- **Preventing Stuck Idempotency Keys During Resolution:**
  1. Phone sends outbox op with `idempotency_key = K1`, `base_version = V_old`.
  2. Server detects version mismatch (`server.version = V_srv`), inserts `sync_conflicts` row (`conflict_id = C1`, `status = 'open'`), caches `{ status: 'conflict', conflict_id: C1, server_version: V_srv, server_payload }` under `K1` in `sync_operations`.
  3. **Client marks `K1` as `conflict` (halting automatic retries of `K1`!)** and stores the conflict record locally in Dexie `sync_conflicts` keyed by `C1`.
  4. User chooses **Keep My Local Version**, **Use Server Version**, or **Merge Manually**.
  5. **Resolution creates a BRAND-NEW `resolution_idempotency_key = K2`** and sends `POST /api/sync/conflicts/{C1}/resolve` with:
     - `idempotency_key: K2` (never reuses `K1`!)
     - `base_version: V_srv` (the server version shown in the conflict)
     - `resolution`: `'keep_local' | 'keep_server' | 'manual_merge'`
     - `merged_payload`: full record (required for `keep_local` and `manual_merge`)
  6. **Where `K2` is stored (Single Consistent Rule):** Inside the same exclusive advisory-locked transaction, `K2` is recorded in **both**:
     - **`sync_operations`** with `operation_type = 'resolve_conflict'`, `idempotency_key = K2`, `entity_type = C1.entity_type`, `entity_id = C1.entity_id`, `base_version = V_srv`, `resulting_version`, `result_status`, and exact cached `response_payload`.
     - **`sync_conflicts`** on `C1.resolution_idempotency_key = K2` (`UNIQUE` among non-null values).
     *(Double protection: `UNIQUE (user_id, idempotency_key)` on `sync_operations` + `UNIQUE` on `sync_conflicts.resolution_idempotency_key` guarantee a resolution can never apply twice.)*
  7. **Server handling & exact cached response formats:**
     - **Duplicate `K2` retry:** `K2` already exists in `sync_operations` → return its cached `response_payload` verbatim without re-applying anything.
     - **Already resolved `C1` (different key `K3` from another device):** Record `K3` in `sync_operations` (`result_status = 'already_resolved'`) and return `{ "status": "already_resolved", "conflict_id": "<C1>", "resolution": "<prior_choice>", "resolved_at": "<iso>" }` without overwriting `C1.resolution_idempotency_key`.
     - **`keep_server`:** Mark `C1.status = 'resolved'`, `C1.resolution = 'keep_server'`, `C1.resolution_idempotency_key = K2`, `resolved_at = now()`; cache & return `{ "status": "resolved", "conflict_id": "<C1>", "resolution": "keep_server", "resulting_version": <V_srv>, "record": { ... } }`.
     - **`keep_local` / `manual_merge` (base version matches):** Apply full record update, increment `version`, trigger assigns fresh `sync_seq`, mark `C1.status = 'resolved'`, `C1.resolution = '<choice>'`, `C1.resolution_idempotency_key = K2`, `resolved_at = now()`; cache & return `{ "status": "resolved", "conflict_id": "<C1>", "resolution": "<choice>", "resulting_version": <V_new>, "record": { ... } }`.
     - **Stale again (`server.version != base_version`):** Explicitly mark **`C1.status = 'resolved'`**, **`C1.resolution = 'superseded'`**, `C1.resolution_idempotency_key = K2`, `C1.resolved_at = now()`; insert new open conflict **`C2`** with the latest `server_version` and `server_payload`; cache & return `{ "status": "conflict", "superseded_conflict_id": "<C1>", "conflict_id": "<C2>", "server_version": <V_latest>, "server_payload": { ... } }`.
  8. **Cross-device conflict-cache refresh:** Whenever a sync cycle completes online (or when the user opens the Conflicts view), the client calls `GET /api/sync/conflicts?status=open` and reconciles its local Dexie `sync_conflicts` cache—marking any conflict no longer returned as `open` (resolved or superseded on another device) as `resolved` locally so stale open badges never linger.
- **Retry backoff:** Transient errors (`network`, `502`/`503`/`504`): `2s → 5s → 15s → 30s → 60s` (cap `5 min`). `401`: pause without incrementing permanent failure. `400`/`422`: mark `failed` immediately for user review.

---

## 6. IndexedDB (Dexie.js) Local Database Structure

All domain & join stores use **single UUID `id` primary keys** matching PostgreSQL (enabling clean unlink/relink sync without composite-key collisions).

| Category | Object Store | Primary Key | Key Indexes |
|---|---|---|---|
| **Identity** | `users` | `id` | `google_sub` |
| **Mutable Entities** | `accounts` | `id` | `category`, `purpose_label`, `deleted_at`, `sync_status` |
| | `learning_tracks` | `id` | `status`, `sort_order`, `deleted_at`, `sync_status` |
| | `roadmap_topics` | `id` | `track_id`, `parent_topic_id`, `status`, `sort_order`, `deleted_at`, `sync_status` |
| | `learning_resources` | `id` | `status`, `resource_type`, `category`, `last_studied_at`, `deleted_at`, `sync_status` |
| | `ai_conversations` | `id` | `platform`, `account_id`, `status`, `last_activity_at`, `deleted_at`, `sync_status` |
| | `projects` | `id` | `status`, `deleted_at`, `sync_status` |
| | `tasks` | `id` | `status`, `priority`, `due_at`, `deleted_at`, `sync_status` |
| | `reminders` | `id` | `status`, `remind_at`, `task_id`, `resource_id`, `deleted_at`, `sync_status` |
| | `weekly_reviews` | `id` | `week_start_date`, `deleted_at`, `sync_status` |
| | `focus_sessions` | `id` | `status`, `resource_id`, `task_id`, `started_at`, `deleted_at`, `sync_status` |
| | `deleted_items` | `id` | `[entity_type+entity_id]`, `purge_after` |
| **Join Tables (UUID PKs)** | `track_resources` | `id` | `track_id`, `resource_id`, `deleted_at`, `sync_status` |
| | `track_conversations` | `id` | `track_id`, `conversation_id`, `deleted_at`, `sync_status` |
| | `track_projects` | `id` | `track_id`, `project_id`, `deleted_at`, `sync_status` |
| | `project_resources` | `id` | `project_id`, `resource_id`, `deleted_at`, `sync_status` |
| | `project_conversations` | `id` | `project_id`, `conversation_id`, `deleted_at`, `sync_status` |
| | `resource_accounts` | `id` | `resource_id`, `account_id`, `deleted_at`, `sync_status` |
| | `task_links` | `id` | `task_id`, `resource_id`, `project_id`, `track_id`, `conversation_id`, `topic_id`, `deleted_at`, `sync_status` |
| **Append-Only Streams** | `activity_logs` | `id` | `entity_type`, `entity_id`, `occurred_at` |
| | `notification_logs` | `id` | `reminder_id`, `sent_at` |
| **Local Projection Cache** | `sync_conflicts` | `id` *(matches server `conflict_id` UUID)* | `entity_type`, `entity_id`, `original_idempotency_key`, `status`, `detected_at`, `resolved_at` |
| **Local Sync Meta** | `sync_outbox` | `idempotency_key` | `++seq`, `entity_type`, `entity_id`, `status`, `next_retry_at` |
| | `sync_meta` | `key` | `device_id`, `last_pull_cursor`, `last_synced_at`, `schema_version` |

---

## 7. Notifications & Reminders Recurrence Specification (Module 7)

### Phased Delivery
1. **Stage A (Phase 5):** In-app reminders + Desktop Browser `Notification` API (works when tab/app is open; flags overdue items as `missed` when reopened).
2. **Stage B (Next):** Android PWA **Web Push (VAPID)** (free, open-standard; realistic caveat: Render Free sleeps after 15 min idle, so background checks require an external free trigger like a GitHub Actions cron and exact-minute delivery is never guaranteed on Android Doze/offline devices).
3. **Optional / Deferred:** Email notifications.

### Exact Recurrence Calculation Rules (Calculated in `Asia/Kolkata`, Stored in UTC)
| `repeat_rule` | Next Trigger Calculation After Completion / Trigger |
|---|---|
| `once` | No next trigger; moves to `completed` (or `missed` if past due and unacknowledged). |
| `retry_30m` | Sets `remind_at = max(now(), remind_at) + 30 min`, increments `retry_count`. Stops when user marks `completed` or cancels (optional UI cap notice after repeated retries). |
| `daily_until_done` | Adds `+1 calendar day` at the same local wall-clock time (`Asia/Kolkata`) until user marks `completed`. |
| `weekly` | Uses `repeat_weekdays` (array of integers `0=Sun..6=Sat`, or defaults to the weekday of the original `remind_at`). Advances to the **next matching calendar day** in `Asia/Kolkata` at the original local wall-clock time. |
| `custom` | Adds `repeat_interval_minutes` to `remind_at`. If the device/app was offline for multiple intervals, jumps to the next future slot `> now()` (recording one `missed` log entry rather than spamming dozens of duplicate alerts). |

---

## 8. Zero-Budget Hosting & Verified Free-Tier Caveats

Verified against official provider documentation (to be re-checked right before creating accounts in Phase 1/Phase 6; never auto-upgrade any plan):

| Layer | Provider | Current Free-Tier Terms | Credit Card? | Important Caveats |
|---|---|---|---|---|
| **Frontend + Proxy** | **Cloudflare Pages + Functions** | Static assets free & unlimited; Functions share **100,000 Workers Free requests/day** | No | Monitor proxy upstream wait time vs. Render cold start. |
| **Database** | **Neon PostgreSQL** | **100 CU-hours/project**, **1 GB storage**, **5 GB public network transfer**, scale-to-zero after **5 min idle** | No | 6-hour history only—regular downloadable JSON backups are essential. |
| **Backend** | **Render Free Web Service** | **512 MB RAM**, **750 hrs/mo**, **5 GB bandwidth/mo**, spins down after **15 min idle (~1 min cold start)** | No | **Official caveat:** Render explicitly states free instances are intended for **testing and hobby projects, not production applications**. Do **not** promise production-grade 24/7 availability at ₹0. |
| **Identity** | **Google OAuth 2.0 / OIDC** | Free for personal OAuth login | No | **Google OAuth Testing Mode rule:** Authorizations granted by test users **expire 7 days after consent** (and refresh tokens expire if offline access was requested). Confirm whether keeping a server-side opaque session (not relying on Google refresh tokens) or configuring the consent screen properly best suits your workflow during Phase 1. |
| **Source Control** | **GitHub (Private Repo)** | Free private repositories | No | Keep private; never commit `.env`. |

*(Provisional arrangement for development & personal testing; offline-first IndexedDB + portable PostgreSQL + regular JSON backups ensure you can move providers anytime.)*

---

## 9. Python Version & Unresolved Items

- **Python:** Test installing Phase 1 dependencies in a local virtualenv using default **Python 3.14.5** first; evaluate Python 3.12 (with your approval) only if any required wheel is missing.
- **Open Verification Gates Before Final Approval / Deployment:**
  1. Test Render ~1 min cold-start latency through Cloudflare Pages Functions proxy (Phase 6).
  2. Verify Google OAuth Consent Screen Testing Mode behavior & 7-day expiry impact on UX (Phase 1).
  3. Test Python 3.14 dependency wheel compatibility (Phase 1).
  4. Benchmark Universal Search response time with realistic seeded data (Phase 3).
## 10. Draft v1.5 Change Summary & Remaining Gates

### Changes Applied in Draft v1.5
1. **PostgreSQL schema `USAGE` permission:** Added explicit `GRANT USAGE ON SCHEMA public TO mlh_app;` and `GRANT USAGE, CREATE ON SCHEMA public TO mlh_migrator;` in `DATABASE.md` §1, explaining `USAGE` (access existing objects) vs. `CREATE` (create schema objects — forbidden to `mlh_app`).
2. **Immutable Google identity protection:** Replaced table-level `UPDATE` on `users` with explicit column-level `UPDATE` grants protecting **`users.id`** and **`users.google_sub`** (plus optional defense-in-depth trigger note), while keeping initial `INSERT` and legitimate profile/preference updates working.
3. **Unambiguous permission setup:** Documented schema `USAGE`, table/column grants, sequence grants, function ownership/execution (`REVOKE ALL FROM PUBLIC`), and `ALTER DEFAULT PRIVILEGES` hygiene.

### Remaining Verification Gates (No Tests Executed Yet)
1. **Database trigger, schema `USAGE` & permission tests (Phase 1 & 4):** Verify `mlh_app` can access tables via `USAGE`, cannot `CREATE` objects or modify `users.id`/`users.google_sub`, cannot directly write `sync_tombstones` or mutate append-only logs, and that hard-deleting an entity/cascaded join row emits tombstones via `SECURITY DEFINER`.
2. **Two-connection pull concurrency test (Phase 4):** Verify a write committing while `GET /api/sync/pull` waits on `pg_advisory_xact_lock_shared` is returned immediately under `READ COMMITTED`.
3. **Render Free cold-start timeout via Cloudflare Pages Functions (Phase 6).**
4. **Google OAuth Testing Mode 7-day expiry UX impact (Phase 1).**
5. **Python 3.14 wheel availability (Phase 1) & Universal Search benchmark (Phase 3).**
