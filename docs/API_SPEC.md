# My Learning Hub — REST API Specification

> **Document Status:** Draft v1.0 (Aligned to Approved Baseline: `ARCHITECTURE.md` & `DATABASE.md` Draft v1.5)  
> **Base Path:** `/api` (proxied same-origin via Cloudflare Pages Functions in production)  
> **Transport:** HTTPS in production; JSON UTF-8; UTC ISO-8601 timestamps  
> **Budget Target:** Strictly ₹0  
> **Last Updated:** 2026-12-23

---

## 1. Global API Conventions

### 1.1 Authentication, Headers & CSRF
- **Public endpoints:** `GET /api/health`, `GET /api/auth/login`, `GET /api/auth/callback` (all other endpoints require a valid session).
- **Session Cookie:** `mlh_session` (`HttpOnly; Secure; SameSite=Lax; Path=/`) — SHA-256 hash validated against `user_sessions`.
- **CSRF Protection (Required on every `POST`, `PUT`, `PATCH`, `DELETE` except OAuth callback):**
  - `Origin` header must match `ALLOWED_FRONTEND_ORIGIN` (`Referer` fallback).
  - `X-CSRF-Token` header must match `mlh_csrf` cookie / SHA-256 hash stored in `user_sessions.csrf_token_hash` (via `hmac.compare_digest`).
  - State-changing operations **never** use `GET`.
- **Optional Client Header:** `X-Device-Id: <uuid>` (identifies browser profile for `sync_operations` / `push_subscriptions`).

### 1.2 Standard Error Envelope
Every non-2xx response returns consistent JSON:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable explanation safe to display in UI.",
    "details": [
      { "field": "progress_percent", "issue": "must be between 0 and 100" }
    ]
  }
}
```

| HTTP Status | `error.code` | When Returned |
|---|---|---|
| `400` | `bad_request` | Malformed query/payload, invalid cursor, invalid backup schema |
| `401` | `unauthenticated` | Missing/expired/revoked `mlh_session` cookie (client pauses sync, keeps outbox) |
| `403` | `forbidden` / `csrf_invalid` / `unauthorized_user` | `sub != ALLOWED_GOOGLE_SUB`, bad `Origin`, bad/missing `X-CSRF-Token` |
| `404` | `not_found` | Record missing, soft-deleted (for active-only routes), or belongs to another user |
| `409` | `conflict` / `duplicate_account` / `duplicate_week` | Version mismatch, duplicate active `(service_name, registered_email)`, duplicate active weekly review |
| `422` | `validation_error` | Pydantic validation failure (bad URL scheme, progress out of `0–100`, invalid enum) |
| `429` | `rate_limited` | Optional lightweight protection on auth endpoints |
| `502`/`503`/`504` | `upstream_unavailable` | Render cold start / temporary outage (proxy returns clean JSON) |

### 1.3 Validation Rules
- **UUIDs:** Strict RFC 4122 UUID strings.
- **URLs:** Only `http://` and `https://` allowed (blocks `javascript:` / `data:`).
- **Progress:** Integer `0 <= progress_percent <= 100`.
- **Timestamps:** UTC ISO-8601 (`2026-12-23T18:15:00Z`).
- **Pagination (List endpoints):** `?limit=50&offset=0` (default `50`, max `200`). Sync pull uses cursor pagination (`?cursor=0&limit=200`, max `500`).
- **Secrets Guard:** `accounts` endpoints accept **no** password, OTP, recovery code, or cookie fields.

---

## 2. Health & Auth Endpoints

### `GET /api/health` *(Public)*
Cold-start friendly liveness check (no heavy DB query).
- **200:** `{ "status": "ok", "service": "my-learning-hub" }`

### `GET /api/health/db` *(Protected or internal check)*
Verifies PostgreSQL wake-up & `mlh_app` schema `USAGE`.
- **200:** `{ "status": "ok", "db": "connected" }`

### `GET /api/auth/login` *(Public)*
Initiates Google OAuth 2.0 Authorization Code flow with PKCE (`state` stored in short-lived `HttpOnly` cookie).
- **302 Redirect:** Google consent URL.

### `GET /api/auth/callback?code=...&state=...` *(Public, OAuth redirect)*
Exchanges code server-to-server, verifies Google ID token (JWKS, `iss`, `aud`, `exp`, `email_verified`), checks `sub == ALLOWED_GOOGLE_SUB`.
- **302 Redirect** (success): Sets `mlh_session` + `mlh_csrf` host-only cookies, redirects to `/`.
- **403** (`unauthorized_user`): If `sub != ALLOWED_GOOGLE_SUB` (creates no user/session row).

### `GET /api/auth/me`
Returns authenticated user profile & preferences (read-only `id` & `google_sub` never writable via PATCH).
- **200:** `{ "id", "email", "full_name", "avatar_url", "timezone", "weekly_review_day", "recycle_bin_retention_days", "notification_prefs", "session_expires_at" }`

### `PATCH /api/auth/me/preferences`
Updates allowed profile/preference fields only (`full_name`, `timezone`, `weekly_review_day`, `recycle_bin_retention_days`, `notification_prefs`). Attempts to include `id` or `google_sub` are rejected with `422`.

### `POST /api/auth/logout`
Deletes `user_sessions` row, clears `mlh_session` & `mlh_csrf` cookies.
- **200:** `{ "status": "revoked" }` *(Client wipes IndexedDB after confirmation; offline sign-out is clearly distinguished in UI.)*

### `POST /api/auth/logout-all`
Revokes all `user_sessions` rows for the user.
- **200:** `{ "status": "all_revoked", "revoked_count": 2 }`

---

## 3. Dashboard (`GET /api/dashboard`)

### `GET /api/dashboard`
Returns aggregated overview computed strictly from active (`deleted_at IS NULL`) records:
```json
{
  "counts": {
    "total_resources": 42,
    "resources_in_progress": 5,
    "resources_completed": 18,
    "resources_paused": 7,
    "pending_tasks": 9,
    "active_projects": 3,
    "upcoming_reminders": 2,
    "open_conflicts": 0
  },
  "continue_learning": [ /* top 5 in_progress/paused resources by last_studied_at DESC */ ],
  "recent_conversations": [ /* top 5 ai_conversations by last_activity_at DESC */ ],
  "upcoming_reminders": [ /* next 5 scheduled/missed reminders */ ],
  "recent_activity": [ /* latest 10 activity_logs */ ],
  "weekly_summary": {
    "week_start_date": "2026-12-21",
    "week_end_date": "2026-12-27",
    "resources_completed": 2,
    "resources_progressed": 4,
    "tasks_completed": 11,
    "study_minutes": 340
  }
}
```

---

## 4. Core Domain CRUD Endpoints (Modules 2–6, 8, 12)

All mutable entities support the standard REST contract below (each mutation also works offline via `POST /api/sync/push`). Direct mutations enforce optimistic locking via optional `base_version` on `PATCH`/`DELETE` (`409 Conflict` on mismatch) and automatically trigger `enforce_user_sync_seq()` and `record_sync_tombstone()` (on purge).

| Module | Resource Path | Key Methods & Special Endpoints |
|---|---|---|
| **Learning Resources (Mod 2)** | `/api/resources` | `GET` (filter: `status`, `resource_type`, `category`, `track_id`, `project_id`), `POST`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}` (soft-delete → Recycle Bin), `POST /{id}/reopen` (sets `status='in_progress'`, clears `completed_at`), `POST /{id}/progress` (`progress_percent`, `resume_point`, `resume_seconds`, optional `study_minutes` → logs activity) |
| **AI Conversations (Mod 3)** | `/api/conversations` | `GET` (filter: `platform`, `account_id`, `status`, `track_id`, `project_id`), `POST`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}` (soft-delete) |
| **Accounts (Mod 4)** | `/api/accounts` | `GET` (filter: `category`, `purpose_label`), `POST` (returns `409 duplicate_account` on normalized active duplicate), `GET /{id}`, `PATCH /{id}`, `DELETE /{id}` (soft-delete; linked chats/resources remain active) |
| **Learning Tracks (Mod 5)** | `/api/tracks` | `GET`, `POST`, `GET /{id}` (includes topic tree + linked resources/conversations/projects), `PATCH /{id}`, `DELETE /{id}` (**single deletion group**: soft-deletes track + child `roadmap_topics` under ONE `deleted_items` entry; linked resources/projects/chats/tasks untouched) |
| **Roadmap Topics (Mod 5)** | `/api/roadmap-topics` | `GET` (filter: `track_id`), `POST` (validates parent belongs to same user & same `track_id` + cycle check), `GET /{id}`, `PATCH /{id}` (re-validates same-track parent & cycles), `DELETE /{id}` (soft-delete single topic) |
| **Daily Tasks (Mod 6)** | `/api/tasks` | `GET` (filter: `status`, `priority`, `due_before`, `project_id`, `track_id`, `resource_id`), `POST`, `GET /{id}` (includes active `task_links`), `PATCH /{id}`, `DELETE /{id}` (soft-delete), `POST /{id}/complete` (sets `status='done'`, `completed_at=now()`, logs activity) |
| **Projects (Mod 8)** | `/api/projects` | `GET` (filter: `status`, `technology`, `track_id`), `POST`, `GET /{id}` (includes linked resources, conversations, tasks), `PATCH /{id}`, `DELETE /{id}` (soft-delete) |
| **Focus Sessions (Mod 12)** | `/api/focus-sessions` | `GET`, `POST` (starts running session with `active_segment_started_at = now()`), `GET /{id}`, `POST /{id}/pause` (accumulates `elapsed_seconds`, clears `active_segment_started_at`), `POST /{id}/resume`, `POST /{id}/complete` (saves final notes + optional `activity_logs` entry), `DELETE /{id}` (soft-delete) |

### Hybrid Many-to-Many Link Endpoints
All link tables use UUID PKs + soft-delete (`deleted_at`), supporting safe **link → unlink → relink**:
- `POST /api/links/{join_type}` — Creates active link (or returns existing active link idempotently). Validates both sides belong to `current_user.id`.
  - Allowed `{join_type}`: `track_resources`, `track_conversations`, `track_projects`, `project_resources`, `project_conversations`, `resource_accounts`, `task_links`.
- `DELETE /api/links/{join_type}/{link_id}` — Soft-deletes the link row only (never touches linked entities).

---

## 5. Reminders, Activity, Search & Weekly Reviews (Modules 7, 9, 10, 11)

### Reminders (`/api/reminders`) — Module 7
- `GET /api/reminders` (filter: `status`, `due_before`)
- `POST /api/reminders` (`title`, `message`, `remind_at`, `repeat_rule`, `repeat_weekdays`, `repeat_interval_minutes`, optional `task_id`, `resource_id`)
- `PATCH /api/reminders/{id}` / `DELETE /api/reminders/{id}`
- `POST /api/reminders/{id}/snooze` (`{ "snooze_minutes": 30 }` or `{ "snoozed_until": "<iso>" }`)
- `POST /api/reminders/{id}/complete` (marks `completed` for `once`/`retry_30m`, or computes next `remind_at` in `Asia/Kolkata` for `daily_until_done`/`weekly`/`custom` per `ARCHITECTURE.md` §7)
- `GET /api/reminders/logs` — Pulls `notification_logs` (immutable append-only history)
- `POST /api/push-subscriptions` / `DELETE /api/push-subscriptions/{id}` *(Stage B — Android Web Push VAPID)*

### Activity Timeline (`/api/activity`) — Module 9 *(Append-Only)*
- `GET /api/activity?entity_type=&entity_id=&limit=50&offset=0`
- `POST /api/activity` — Manual study log entry only (`action_type`, `summary`, optional `entity_type`, `entity_id`, `study_minutes`, `occurred_at`). No `PATCH` or `DELETE` endpoints exist.

### Universal Search (`/api/search`) — Module 11
- `GET /api/search?q=<query>&types=<comma-separated>&limit=50`
- Searches all **11 content modules**: `learning_resources`, `ai_conversations`, `accounts`, `projects`, `learning_tracks`, `roadmap_topics`, `tasks`, `reminders`, `activity_logs`, `weekly_reviews`, `focus_sessions`.
- Returns grouped results: `{ "query": "python", "total": 14, "groups": { "learning_resources": [...], "ai_conversations": [...], ... } }`.
- Uses parameterized `ILIKE` queries (target `< 50 ms` to be benchmarked in Phase 3).

### Weekly Reviews (`/api/weekly-reviews`) — Module 10
- `GET /api/weekly-reviews` — Lists past reviews.
- `GET /api/weekly-reviews/current` — Computes real metrics for the current week (Monday–Sunday in `Asia/Kolkata`) + deterministic `suggested_next_actions` from paused/pending/due data; creates/returns draft review.
- `PATCH /api/weekly-reviews/{id}` — Saves `wins_notes`, `blockers_notes`, `next_week_focus`, and `status` (`draft` | `reviewed`).
- `DELETE /api/weekly-reviews/{id}` — Soft-delete.

---

## 6. Offline Synchronisation API (`/api/sync`)

### `POST /api/sync/push`
Accepts up to **50 ordered mutations** from `sync_outbox` (Model A mutable entities & join tables, plus optional append-only `activity_logs` manual creates).

**Request:**
```json
{
  "device_id": "uuid",
  "operations": [
    {
      "idempotency_key": "K1-uuid",
      "entity_type": "learning_resources",
      "entity_id": "uuid",
      "operation_type": "update",
      "base_version": 3,
      "payload": { /* FULL normalized record fields */ }
    }
  ]
}
```
**Response (`200 OK` — per-operation result):**
```json
{
  "results": [
    { "idempotency_key": "K1-uuid", "status": "applied", "resulting_version": 4, "sync_seq": 1082, "record": { ... } },
    { "idempotency_key": "K1b-uuid", "status": "conflict", "conflict_id": "C1-uuid", "server_version": 5, "server_payload": { ... } },
    { "idempotency_key": "K1c-uuid", "status": "rejected", "error": { "code": "validation_error", "message": "..." } }
  ]
}
```

### `GET /api/sync/pull?cursor=<C>&limit=<L>`
- Runs inside an explicit **`READ COMMITTED`** PostgreSQL transaction holding `pg_advisory_xact_lock_shared` until the query completes and commits.
- Default `limit = 200` (max `500`).
- **Response (`200 OK`):**
```json
{
  "changes": [
    { "entity_type": "learning_resources", "sync_seq": 1082, "record": { ... } },
    { "entity_type": "deleted_items", "sync_seq": 1083, "record": { ... } },
    { "entity_type": "activity_logs", "sync_seq": 1084, "record": { ... } }
  ],
  "tombstones": [
    { "entity_type": "project_resources", "entity_id": "uuid", "deleted_version": 2, "sync_seq": 1085, "purged_at": "..." }
  ],
  "next_cursor": 1085,
  "has_more": false
}
```
- Client **must** apply all `changes[]` and `tombstones[]` atomically in IndexedDB **before** updating `last_pull_cursor = next_cursor`.

### `GET /api/sync/conflicts?status=open`
Authoritative conflict list used by clients to reconcile their local Dexie `sync_conflicts` cache after every online sync cycle.

### `POST /api/sync/conflicts/{conflict_id}/resolve`
Resolves conflict `C1` using a **brand-new `idempotency_key` (`K2`)**—never reusing `K1`.
- **Request:**
```json
{
  "idempotency_key": "K2-uuid",
  "base_version": 5,
  "resolution": "manual_merge",
  "merged_payload": { /* FULL record; required for keep_local & manual_merge */ }
}
```
- **200 Response Variants (cached verbatim in `sync_operations` under `K2`):**
  - Success: `{ "status": "resolved", "conflict_id": "C1", "resolution": "manual_merge", "resulting_version": 6, "record": { ... } }`
  - Already resolved (with different key `K3`): `{ "status": "already_resolved", "conflict_id": "C1", "resolution": "keep_server", "resolved_at": "..." }`
  - Stale again (`server.version != base_version`): marks `C1` as `resolved` / **`superseded`**, creates open **`C2`**, returns `{ "status": "conflict", "superseded_conflict_id": "C1", "conflict_id": "C2", "server_version": 7, "server_payload": { ... } }`.

---

## 7. Recycle Bin, Backup & Restore Endpoints (Module 13)

### Recycle Bin (`/api/recycle-bin`)
- `GET /api/recycle-bin` — Reads `deleted_items` (includes grouped topic count for `learning_track`).
- `POST /api/recycle-bin/{deleted_item_id}/restore` — Restores record (and grouped topic hierarchy for `learning_track`) with original UUIDs; deletes `deleted_items` row (trigger emits tombstone).
- `DELETE /api/recycle-bin/{deleted_item_id}?confirm=true` — Permanent purge inside atomic transaction:
  - For `learning_track`: warns with topic count, removes join rows + child topics + track (`SECURITY DEFINER` trigger emits all tombstones).
  - For `roadmap_topic`: explicitly reparents direct children to grandparent (`G` or `NULL`), bumps `version` (trigger bumps `sync_seq`), then hard-deletes topic.
- `POST /api/recycle-bin/empty` (`{ "confirm": true }`) — Permanently purges all Recycle Bin entries safely.

### Backup & Export (`/api/backup`)
- `GET /api/backup/export.json` — Streams full JSON backup per `DATABASE.md` §6 (includes active + soft-deleted records, all 7 join tables with UUIDs, append-only logs, `deleted_items`; strictly excludes `google_sub`, `email`, `user_sessions`, `push_subscriptions`, `sync_operations`, `sync_conflicts`, `sync_tombstones`).
- `GET /api/backup/export.csv?table=<table_name>` — CSV export for flat tables (`learning_resources`, `ai_conversations`, `accounts`, `projects`, `tasks`, `roadmap_topics`, `activity_logs`, `reminders`, `focus_sessions`).
- `POST /api/backup/validate` — Read-only pre-restore validation returning `{ "valid": true, "counts": { ... }, "warnings": [] }` or structured errors **before modifying any data**.
- `POST /api/backup/restore` (`{ "mode": "merge" | "replace", "confirm_replace": false, "backup": { ... } }`) — Atomic topological restore preserving `current_user.id` and generating fresh `sync_seq` values via trigger.
