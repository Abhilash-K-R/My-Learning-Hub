# My Learning Hub — PostgreSQL Database Design Specification

> **Document Status:** Draft v1.5 (Schema USAGE & Immutable Identity Protected — Awaiting Final Approval)  
> **Database Engine:** PostgreSQL (Neon Free Tier recommended; portable standard PostgreSQL 15+)  
> **ORM / Migrations:** SQLAlchemy 2.x + Alembic  
> **Total Tables:** **26 tables** (3 Identity/Device + 10 Mutable Entities + 2 Append-Only Streams + 7 Join + 4 Recovery/Sync)  
> **Scope:** All 13 approved v1 modules + Hybrid Many-to-Many + Recycle Bin + Offline Sync  
> **Last Updated:** 2026-12-23

---

## 1. Design Conventions & Global Rules

1. **Primary Keys:** `UUID` (`gen_random_uuid()` on server or client-provided `crypto.randomUUID()` for offline creates). **Every relationship (join) table also uses a `UUID` primary key** so records can be linked, unlinked (`deleted_at`), and relinked safely without composite-PK collisions.
2. **Timestamps:** Always **`TIMESTAMPTZ`** in **UTC**. Rendered in **`Asia/Kolkata`** on the frontend.
3. **Database-Enforced Ownership Isolation:**
   - Every user-owned table has `user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE`.
   - Every parent table referenced by another user-owned table declares **`UNIQUE (user_id, id)`**.
   - Child tables and all 7 join tables use **composite foreign keys** `(user_id, <fk_col>) REFERENCES <parent>(user_id, id)`—making it **mathematically impossible** in PostgreSQL for one user's record to reference another user's record, even if a service bug ever occurred.
   - *(PostgreSQL 15+ column-list `ON DELETE SET NULL (<fk_col>)` is used on nullable composite FKs so purging a referenced record sets **only** the nullable FK column to `NULL` while preserving `user_id`.)*
4. **Sync Models (Three Explicitly Separated Models — No Ambiguity):**
   - **Mutable Synced Entities (10) & Join Tables (7):** Include `version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1)`, `sync_seq BIGINT NOT NULL`, `created_at`, `updated_at`, and `deleted_at TIMESTAMPTZ NULL`.
   - **Server-Managed Pull-Only Streams & Indexes (`activity_logs`, `notification_logs`, `deleted_items`):** Include `sync_seq BIGINT NOT NULL` and timestamp. **No `version`, no client `update`/`delete`, no conflicts.** (`activity_logs` & `notification_logs` are immutable append-only streams; `deleted_items` is maintained atomically by the server when target entities are soft-deleted, restored, or purged.)
   - **Conflict & Internal Tables:** `sync_conflicts` is authoritative on the server and cached locally in Dexie by `conflict_id` UUID for review; `user_sessions`, `push_subscriptions`, `sync_operations`, and `sync_tombstones` are strictly server-only (`sync_tombstones` delivered inside pull response `tombstones[]`).
5. **Trigger-Enforced Advisory Lock & `sync_seq` (Impossible to Bypass on INSERT *or* UPDATE):**
   ```sql
   CREATE SEQUENCE IF NOT EXISTS global_sync_seq AS BIGINT START WITH 1 INCREMENT BY 1;

   CREATE OR REPLACE FUNCTION enforce_user_sync_seq()
   RETURNS TRIGGER AS $$
   BEGIN
     IF TG_OP = 'UPDATE' AND NEW.user_id IS DISTINCT FROM OLD.user_id THEN
       RAISE EXCEPTION 'Changing user_id on synced rows is forbidden';
     END IF;
     -- Strictly serializes per user inside the active transaction BEFORE allocating sync_seq
     PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 0));
     NEW.sync_seq := nextval('global_sync_seq');
     RETURN NEW;
   END;
   $$ LANGUAGE plpgsql;
   ```
   - **`BEFORE INSERT OR UPDATE` trigger** attached to all 10 mutable entity tables, all 7 join tables, and `deleted_items` (so even an accidental raw `UPDATE` that forgets `sync_seq` is automatically serialized and assigned a fresh sequence number).
   - **`BEFORE INSERT` trigger** attached to `activity_logs`, `notification_logs`, and `sync_tombstones`.
   - **Pull Coordination (`READ COMMITTED` Required):** `GET /api/sync/pull` runs inside an explicit **`READ COMMITTED`** transaction, acquires `pg_advisory_xact_lock_shared(hashtextextended(:user_id::text, 0))` **before** querying `changes[]`/`tombstones[]`, and holds the lock until the query finishes and the transaction commits. *(Never use `REPEATABLE READ`, which can freeze a pre-lock snapshot.)*
6. **Database-Enforced Hard-Delete Tombstones (`SECURITY DEFINER` `AFTER DELETE` Trigger):**
   ```sql
   -- Owned by mlh_migrator; locked search_path; cannot be invoked directly by PUBLIC
   CREATE OR REPLACE FUNCTION public.record_sync_tombstone()
   RETURNS TRIGGER
   LANGUAGE plpgsql
   SECURITY DEFINER
   SET search_path = pg_catalog, public
   AS $$
   BEGIN
     -- Skip if the owning user row itself is being deleted (full account wipe)
     IF EXISTS (SELECT 1 FROM public.users WHERE id = OLD.user_id) THEN
       INSERT INTO public.sync_tombstones (user_id, entity_type, entity_id, deleted_version, purged_at)
       VALUES (
         OLD.user_id,
         TG_TABLE_NAME,
         OLD.id,
         NULLIF(pg_catalog.to_jsonb(OLD)->>'version', '')::integer,
         pg_catalog.now()
       );
     END IF;
     RETURN OLD;
   END;
   $$;

   ALTER FUNCTION public.record_sync_tombstone() OWNER TO mlh_migrator;
   REVOKE ALL ON FUNCTION public.record_sync_tombstone() FROM PUBLIC;
   ```
   - `enforce_user_sync_seq()` is likewise owned by `mlh_migrator` with `SET search_path = pg_catalog, public`.
   - Attached as **`AFTER DELETE FOR EACH ROW`** on **all 10 mutable entity tables**, **all 7 join tables**, and **`deleted_items`** (18 tables total).
   - PostgreSQL automatically fires `AFTER DELETE` for **both** direct hard deletes **and** `ON DELETE CASCADE` deletes inside the exact same transaction.
   - Because `record_sync_tombstone()` is **`SECURITY DEFINER`** and owned by `mlh_migrator`, it succeeds even when a normal `mlh_app` transaction hard-deletes a record—while `mlh_app` itself has **no direct `INSERT`, `UPDATE`, or `DELETE` privilege** on `sync_tombstones`.
   - Inserting into `sync_tombstones` triggers `enforce_user_sync_seq()`, which acquires the exclusive per-user advisory lock and assigns a fresh `sync_seq`.
   - **No duplicates:** Application code **never** inserts into `sync_tombstones` directly—this trigger is the single source of truth.
7. **Database Role Separation, Schema Privileges & Explicit Least-Privilege Grants:**
   - **Roles:**
     - **`mlh_migrator` (owner role):** Used **only** during Alembic migrations. Owns schema objects, tables, functions, triggers, and `global_sync_seq`.
     - **`mlh_app` (runtime FastAPI role):** Non-owner role; `NOINHERIT`, **no membership in `mlh_migrator` (cannot `SET ROLE mlh_migrator`)**. Cannot alter functions, disable/drop triggers, or modify schema objects.
   - **Schema Privileges (`USAGE` vs. `CREATE`):**
     - `USAGE` allows a role to look up and access existing objects (tables/sequences) inside a schema; **without `USAGE`, table-level grants alone cannot access those tables**.
     - `CREATE` allows creating/altering new objects inside a schema (and must **never** be granted to `mlh_app`).
     ```sql
     REVOKE ALL ON SCHEMA public FROM PUBLIC;
     GRANT USAGE, CREATE ON SCHEMA public TO mlh_migrator;
     GRANT USAGE ON SCHEMA public TO mlh_app;
     REVOKE CREATE ON SCHEMA public FROM mlh_app;
     ```
   - **Default Privileges & Public Hardening:**
     ```sql
     ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
       REVOKE ALL ON TABLES FROM PUBLIC;
     ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
       REVOKE ALL ON SEQUENCES FROM PUBLIC;
     ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
       REVOKE ALL ON FUNCTIONS FROM PUBLIC;
     ```
   - **Sequence & Function Permissions:**
     - `GRANT USAGE, SELECT ON SEQUENCE public.global_sync_seq TO mlh_app;` (no `UPDATE` / `ALTER`).
     - `public.enforce_user_sync_seq()` and `public.record_sync_tombstone()` are owned by `mlh_migrator`, pinned to `SET search_path = pg_catalog, public`, and have `REVOKE ALL ON FUNCTION ... FROM PUBLIC`. *(Trigger functions fire automatically via table triggers; `mlh_app` never needs direct `EXECUTE`.)*
   - **Explicit Table- & Column-Level Grants for `mlh_app` (No Blanket CRUD):**

   | Table Group | Tables | `mlh_app` Grants | Rationale |
   |---|---|---|---|
   | **Identity & Profile** | `users` | **`SELECT, INSERT` + Column-Level `UPDATE` on** `(email, full_name, avatar_url, timezone, weekly_review_day, recycle_bin_retention_days, notification_prefs, last_login_at, updated_at)` *(NO `UPDATE` on `id` or `google_sub` or `created_at`; NO `DELETE`)* | Initial login can `INSERT` the single authorized user and update profile/prefs, but **`users.id` and `users.google_sub` are immutable at the DB level**. *(Optional defense-in-depth `BEFORE UPDATE` trigger may also reject changes to `id` / `google_sub`.)* |
   | **Sessions & Push** | `user_sessions`, `push_subscriptions` | `SELECT, INSERT, UPDATE, DELETE` | Create, touch `last_used_at`, revoke/logout, deactivate/remove expired |
   | **Mutable Domain Entities (10)** | `accounts`, `learning_tracks`, `roadmap_topics`, `learning_resources`, `ai_conversations`, `projects`, `tasks`, `reminders`, `weekly_reviews`, `focus_sessions` | `SELECT, INSERT, UPDATE, DELETE` | Normal CRUD, soft-delete, restore, and confirmed Recycle Bin purge |
   | **Join Tables (7)** | `track_resources`, `track_conversations`, `track_projects`, `project_resources`, `project_conversations`, `resource_accounts`, `task_links` | `SELECT, INSERT, UPDATE, DELETE` | Link, soft-unlink, relink, and purge cleanup |
   | **Recycle Bin Index (1)** | `deleted_items` | `SELECT, INSERT, UPDATE, DELETE` | Server-managed upsert on soft-delete, delete on restore/purge |
   | **Append-Only Event Streams (2)** | `activity_logs`, `notification_logs` | **`SELECT, INSERT` ONLY** *(no `UPDATE`, no `DELETE`)* | Strictly immutable history. *(PostgreSQL FK `ON DELETE SET NULL (reminder_id)` executes as table owner `mlh_migrator`, so purging a reminder still works cleanly!)* |
   | **Idempotency Ledger (1)** | `sync_operations` | `SELECT, INSERT` *(no `UPDATE`, no `DELETE`)* | Immutable idempotency receipts (periodic pruning performed separately by `mlh_migrator` maintenance script if ever needed) |
   | **Conflict Audit (1)** | `sync_conflicts` | `SELECT, INSERT, UPDATE` *(no `DELETE`)* | Open conflicts and mark `resolved` / `superseded` with `K2`; audit retained |
   | **Purge Tombstones (1)** | `sync_tombstones` | **`SELECT` ONLY** *(no `INSERT`, no `UPDATE`, no `DELETE`)* | Populated **exclusively** by `SECURITY DEFINER` trigger `record_sync_tombstone()`; runtime cannot forge or tamper with tombstones |

8. **Domain Integrity:** `TEXT` + `CHECK` constraints (portable, zero-lock evolution), `SMALLINT` progress `0–100`, strictly **no passwords/OTPs/cookies/recovery codes** in `accounts`, and **no binary blobs** (`BYTEA`) for PDFs.

---

## 2. Complete Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    users ||--o{ user_sessions : has
    users ||--o{ push_subscriptions : registers
    users ||--o{ accounts : owns
    users ||--o{ learning_tracks : owns
    users ||--o{ roadmap_topics : owns
    users ||--o{ learning_resources : owns
    users ||--o{ ai_conversations : owns
    users ||--o{ projects : owns
    users ||--o{ tasks : owns
    users ||--o{ reminders : owns
    users ||--o{ notification_logs : receives
    users ||--o{ activity_logs : logs
    users ||--o{ weekly_reviews : records
    users ||--o{ focus_sessions : tracks
    users ||--o{ deleted_items : trashes
    users ||--o{ sync_operations : syncs
    users ||--o{ sync_conflicts : resolves
    users ||--o{ sync_tombstones : purges

    learning_tracks ||--o{ roadmap_topics : contains
    roadmap_topics ||--o{ roadmap_topics : nests

    accounts ||--o{ ai_conversations : used_for
    accounts ||--o{ resource_accounts : linked_to
    learning_resources ||--o{ resource_accounts : uses

    learning_tracks ||--o{ track_resources : links
    learning_resources ||--o{ track_resources : in_track

    learning_tracks ||--o{ track_conversations : links
    ai_conversations ||--o{ track_conversations : in_track

    learning_tracks ||--o{ track_projects : links
    projects ||--o{ track_projects : in_track

    projects ||--o{ project_resources : links
    learning_resources ||--o{ project_resources : supports

    projects ||--o{ project_conversations : links
    ai_conversations ||--o{ project_conversations : supports

    tasks ||--o{ task_links : connects
    learning_resources ||--o{ task_links : target
    projects ||--o{ task_links : target
    learning_tracks ||--o{ task_links : target
    ai_conversations ||--o{ task_links : target
    roadmap_topics ||--o{ task_links : target

    tasks ||--o{ reminders : triggers
    learning_resources ||--o{ reminders : reminds_for
    reminders ||--o{ notification_logs : logs

    learning_resources ||--o{ focus_sessions : studied_in
    tasks ||--o{ focus_sessions : focused_on
```

---

## 3. Exact Table Definitions (26 Tables Total)

### 3.1 Identity, Auth & Device Tables (3 Tables)

#### 1. `users`
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | Internal user ID |
| `google_sub` | `TEXT` | `NOT NULL UNIQUE` | Immutable Google subject identifier |
| `email` | `TEXT` | `NOT NULL` | Display/contact email from Google OIDC |
| `full_name` | `TEXT` | `NOT NULL` | Dashboard greeting name |
| `avatar_url` | `TEXT` | `NULL` | Optional Google profile photo URL |
| `timezone` | `TEXT` | `NOT NULL DEFAULT 'Asia/Kolkata'` | Display timezone |
| `weekly_review_day` | `SMALLINT` | `NOT NULL DEFAULT 0 CHECK (weekly_review_day BETWEEN 0 AND 6)` | `0` = Sunday |
| `recycle_bin_retention_days` | `SMALLINT` | `NOT NULL DEFAULT 30 CHECK (recycle_bin_retention_days BETWEEN 7 AND 365)` | Default 30 days |
| `notification_prefs` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | In-app/browser/push settings |
| `last_login_at` | `TIMESTAMPTZ` | `NULL` | |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

#### 2. `user_sessions` *(Server-only — never synced, excluded from backups)*
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `token_hash` | `TEXT` | `NOT NULL UNIQUE` | SHA-256 hash of opaque `HttpOnly` session cookie |
| `csrf_token_hash` | `TEXT` | `NOT NULL` | SHA-256 hash of per-session CSRF token |
| `device_label` | `TEXT` | `NULL` | e.g., `"Chrome Windows"` |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Enforced independently on every request |
| `last_used_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

**Indexes:** `(user_id)`, `(expires_at)`

#### 3. `push_subscriptions` *(Phase 5 Web Push VAPID; server-only, excluded from backups)*
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `device_id` | `UUID` | `NOT NULL` | Client browser profile ID |
| `endpoint` | `TEXT` | `NOT NULL UNIQUE` | Web Push endpoint URL |
| `p256dh_key` | `TEXT` | `NOT NULL` | Public encryption key |
| `auth_key` | `TEXT` | `NOT NULL` | Auth secret |
| `user_agent` | `TEXT` | `NULL` | Friendly label |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT true` | Set `false` on `410 Gone` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

**Indexes:** `(user_id, is_active)`

---

### 3.2 Mutable Domain Entity Tables (10 Tables)

*(Every table in §3.2 includes: `UNIQUE (user_id, id)` for composite FK ownership, `version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1)`, `sync_seq BIGINT NOT NULL` **with NO default**, `created_at`, `updated_at`, and `deleted_at TIMESTAMPTZ NULL`.)*

#### 4. `accounts` (Module 4 — Strictly NO passwords, OTPs, recovery codes, or cookies)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `service_name` | `TEXT` | `NOT NULL` | |
| `registered_email` | `TEXT` | `NOT NULL` | |
| `category` | `TEXT` | `NOT NULL` | `ai` \| `code` \| `hosting` \| `college` \| `course` \| `internship` \| `other` |
| `purpose_label` | `TEXT` | `NOT NULL DEFAULT 'personal'` | `personal` \| `college` \| `projects` \| `work` \| `learning` \| `other` |
| `login_url` | `TEXT` | `NULL` | `http://` or `https://` |
| `notes` | `TEXT` | `NULL` | Non-secret notes |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`  
**Partial Unique Index (Case-Insensitive & Trimmed):**
```sql
CREATE UNIQUE INDEX uq_accounts_user_service_email_active
  ON accounts (user_id, lower(btrim(service_name)), lower(btrim(registered_email)))
  WHERE deleted_at IS NULL;
```
**Indexes:** `(user_id, deleted_at)`, `(user_id, category)`, `(user_id, sync_seq)`

#### 5. `learning_tracks` (Module 5 — Unlimited Learning Tracks)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `title` | `TEXT` | `NOT NULL` | |
| `description` | `TEXT` | `NULL` | |
| `color_hex` | `TEXT` | `NULL` | Optional hex, e.g., `#F59E0B` |
| `status` | `TEXT` | `NOT NULL DEFAULT 'active'` | `active` \| `paused` \| `completed` \| `archived` |
| `progress_percent` | `SMALLINT` | `NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100)` | Manual |
| `sort_order` | `INTEGER` | `NOT NULL DEFAULT 0` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`, `CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$')`  
**Indexes:** `(user_id, deleted_at, sort_order)`, `(user_id, sync_seq)`

#### 6. `roadmap_topics` (Module 5 — Nested Topics & Subtopics)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `track_id` | `UUID` | `NOT NULL` | Composite FK below |
| `parent_topic_id` | `UUID` | `NULL` | Self-referencing composite FK below |
| `title` | `TEXT` | `NOT NULL` | |
| `description` | `TEXT` | `NULL` | |
| `status` | `TEXT` | `NOT NULL DEFAULT 'not_started'` | `not_started` \| `in_progress` \| `paused` \| `completed` |
| `progress_percent` | `SMALLINT` | `NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100)` | Manual |
| `notes` | `TEXT` | `NULL` | |
| `next_action` | `TEXT` | `NULL` | |
| `sort_order` | `INTEGER` | `NOT NULL DEFAULT 0` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:**
- `UNIQUE (user_id, id)`
- `UNIQUE (user_id, track_id, id)` *(enables same-track parent ownership FK below)*
- `FOREIGN KEY (user_id, track_id) REFERENCES learning_tracks(user_id, id) ON DELETE RESTRICT`
- `FOREIGN KEY (user_id, track_id, parent_topic_id) REFERENCES roadmap_topics(user_id, track_id, id) ON DELETE RESTRICT` *(PostgreSQL guarantees parent belongs to the **exact same user AND exact same learning track**; root topics with `parent_topic_id IS NULL` pass via standard `MATCH SIMPLE`; explicit reparenting runs before purge)*
- `CHECK (parent_topic_id IS NULL OR parent_topic_id <> id)` *(deeper cycle check enforced in service layer)*  
**Indexes:** `(user_id, track_id, parent_topic_id, sort_order) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

#### 7. `learning_resources` (Module 2)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `title` | `TEXT` | `NOT NULL` | |
| `url` | `TEXT` | `NULL` | `http://` or `https://` |
| `resource_type` | `TEXT` | `NOT NULL DEFAULT 'other'` | `youtube` \| `course` \| `documentation` \| `website` \| `article` \| `pdf` \| `tutorial` \| `other` |
| `category` | `TEXT` | `NULL` | |
| `creator_platform` | `TEXT` | `NULL` | |
| `status` | `TEXT` | `NOT NULL DEFAULT 'not_started'` | `not_started` \| `in_progress` \| `paused` \| `completed` |
| `progress_percent` | `SMALLINT` | `NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100)` | Manual |
| `resume_point` | `TEXT` | `NULL` | e.g., `01:25:30` |
| `resume_seconds` | `INTEGER` | `NULL CHECK (resume_seconds IS NULL OR resume_seconds >= 0)` | Optional YouTube `?t=` jump |
| `start_date` | `DATE` | `NULL` | |
| `last_studied_at` | `TIMESTAMPTZ` | `NULL` | |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | Cleared when reopened |
| `notes` | `TEXT` | `NULL` | |
| `next_action` | `TEXT` | `NULL` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`  
**Indexes:** `(user_id, status) WHERE deleted_at IS NULL`, `(user_id, last_studied_at DESC) WHERE deleted_at IS NULL`, `(user_id, category) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

#### 8. `ai_conversations` (Module 3)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `account_id` | `UUID` | `NULL` | Composite FK below |
| `title` | `TEXT` | `NOT NULL` | |
| `platform` | `TEXT` | `NOT NULL` | `chatgpt` \| `gemini` \| `claude` \| `other` |
| `platform_other_name` | `TEXT` | `NULL` | Used when `platform = 'other'` |
| `url` | `TEXT` | `NULL` | Original conversation URL |
| `category` | `TEXT` | `NULL` | |
| `status` | `TEXT` | `NOT NULL DEFAULT 'active'` | `active` \| `paused` \| `completed` \| `archived` |
| `last_activity_at` | `TIMESTAMPTZ` | `NULL` | |
| `last_discussed_topic` | `TEXT` | `NULL` | |
| `next_action` | `TEXT` | `NULL` | |
| `notes` | `TEXT` | `NULL` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:**
- `UNIQUE (user_id, id)`
- `FOREIGN KEY (user_id, account_id) REFERENCES accounts(user_id, id) ON DELETE SET NULL (account_id)` *(PostgreSQL 15+ column-list form)*  
**Indexes:** `(user_id, platform) WHERE deleted_at IS NULL`, `(user_id, account_id) WHERE deleted_at IS NULL`, `(user_id, last_activity_at DESC) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

#### 9. `projects` (Module 8)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `title` | `TEXT` | `NOT NULL` | |
| `description` | `TEXT` | `NULL` | |
| `technologies` | `TEXT[]` | `NOT NULL DEFAULT '{}'` | |
| `github_url` | `TEXT` | `NULL` | |
| `live_url` | `TEXT` | `NULL` | |
| `status` | `TEXT` | `NOT NULL DEFAULT 'planning'` | `planning` \| `in_progress` \| `on_hold` \| `completed` |
| `pending_features` | `TEXT` | `NULL` | |
| `next_development_task` | `TEXT` | `NULL` | |
| `notes` | `TEXT` | `NULL` | |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`  
**Indexes:** `(user_id, status) WHERE deleted_at IS NULL`, `GIN (technologies)`, `(user_id, sync_seq)`

#### 10. `tasks` (Module 6)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `title` | `TEXT` | `NOT NULL` | |
| `description` | `TEXT` | `NULL` | |
| `priority` | `TEXT` | `NOT NULL DEFAULT 'medium'` | `low` \| `medium` \| `high` \| `urgent` |
| `status` | `TEXT` | `NOT NULL DEFAULT 'todo'` | `todo` \| `in_progress` \| `done` \| `cancelled` |
| `due_at` | `TIMESTAMPTZ` | `NULL` | |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | |
| `notes` | `TEXT` | `NULL` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`  
**Indexes:** `(user_id, status, due_at) WHERE deleted_at IS NULL`, `(user_id, priority) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

#### 11. `reminders` (Module 7)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `title` | `TEXT` | `NOT NULL` | |
| `message` | `TEXT` | `NULL` | |
| `task_id` | `UUID` | `NULL` | Composite FK below |
| `resource_id` | `UUID` | `NULL` | Composite FK below |
| `remind_at` | `TIMESTAMPTZ` | `NOT NULL` | Next trigger time (UTC) |
| `repeat_rule` | `TEXT` | `NOT NULL DEFAULT 'once'` | `once` \| `retry_30m` \| `daily_until_done` \| `weekly` \| `custom` |
| `repeat_weekdays` | `SMALLINT[]` | `NULL` | Optional `0=Sun..6=Sat` for `weekly` |
| `repeat_interval_minutes` | `INTEGER` | `NULL CHECK (repeat_interval_minutes IS NULL OR repeat_interval_minutes > 0)` | Used for `custom` |
| `status` | `TEXT` | `NOT NULL DEFAULT 'scheduled'` | `scheduled` \| `snoozed` \| `missed` \| `completed` \| `cancelled` |
| `snoozed_until` | `TIMESTAMPTZ` | `NULL` | |
| `last_triggered_at` | `TIMESTAMPTZ` | `NULL` | |
| `retry_count` | `SMALLINT` | `NOT NULL DEFAULT 0` | |
| `completed_at` | `TIMESTAMPTZ` | `NULL` | |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:**
- `UNIQUE (user_id, id)`
- `FOREIGN KEY (user_id, task_id) REFERENCES tasks(user_id, id) ON DELETE SET NULL (task_id)`
- `FOREIGN KEY (user_id, resource_id) REFERENCES learning_resources(user_id, id) ON DELETE SET NULL (resource_id)`  
**Indexes:** `(user_id, status, remind_at) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

#### 12. `weekly_reviews` (Module 10)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `week_start_date` | `DATE` | `NOT NULL` | |
| `week_end_date` | `DATE` | `NOT NULL` | `CHECK (week_end_date >= week_start_date)` |
| `metrics_snapshot` | `JSONB` | `NOT NULL` | Factual counts from DB |
| `suggested_next_actions` | `JSONB` | `NOT NULL DEFAULT '[]'::jsonb` | |
| `wins_notes` | `TEXT` | `NULL` | Searchable |
| `blockers_notes` | `TEXT` | `NULL` | Searchable |
| `next_week_focus` | `TEXT` | `NULL` | Searchable |
| `status` | `TEXT` | `NOT NULL DEFAULT 'draft'` | `draft` \| `reviewed` |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:** `UNIQUE (user_id, id)`  
**Partial Unique Index:** `CREATE UNIQUE INDEX uq_weekly_reviews_user_week_active ON weekly_reviews (user_id, week_start_date) WHERE deleted_at IS NULL;`  
**Indexes:** `(user_id, week_start_date DESC)`, `(user_id, sync_seq)`

#### 13. `focus_sessions` (Module 12)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `resource_id` | `UUID` | `NULL` | Composite FK below |
| `task_id` | `UUID` | `NULL` | Composite FK below |
| `objective` | `TEXT` | `NOT NULL` | Searchable |
| `status` | `TEXT` | `NOT NULL DEFAULT 'running'` | `running` \| `paused` \| `completed` \| `abandoned` |
| `started_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Original session start |
| `active_segment_started_at` | `TIMESTAMPTZ` | `NULL` | Non-null while `running`; enables reload/offline-safe timer |
| `ended_at` | `TIMESTAMPTZ` | `NULL` | |
| `elapsed_seconds` | `INTEGER` | `NOT NULL DEFAULT 0 CHECK (elapsed_seconds >= 0)` | Accumulated active seconds |
| `session_notes` | `TEXT` | `NULL` | Searchable |
| `version` / `sync_seq` / `created_at` / `updated_at` / `deleted_at` | *(mutable standard)* | `sync_seq` has **NO default** | |

**Constraints:**
- `UNIQUE (user_id, id)`
- `FOREIGN KEY (user_id, resource_id) REFERENCES learning_resources(user_id, id) ON DELETE SET NULL (resource_id)`
- `FOREIGN KEY (user_id, task_id) REFERENCES tasks(user_id, id) ON DELETE SET NULL (task_id)`  
**Indexes:** `(user_id, started_at DESC) WHERE deleted_at IS NULL`, `(user_id, sync_seq)`

---

### 3.3 Server-Managed Append-Only Event Streams (2 Tables)

> **Explicit Sync Model:** Both tables below are **immutable append-only event streams**. They have **no `version`**, **no `deleted_at`**, **no update/delete API**, and **never produce conflicts**. Clients pull new rows strictly via `sync_seq`.

#### 14. `notification_logs` (Module 7 — Notification History)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `reminder_id` | `UUID` | `NULL` | Composite FK `ON DELETE SET NULL (reminder_id)` |
| `channel` | `TEXT` | `NOT NULL` | `in_app` \| `browser` \| `web_push` \| `email` |
| `delivery_status` | `TEXT` | `NOT NULL` | `sent` \| `displayed` \| `missed` \| `clicked` \| `dismissed` \| `failed` |
| `error_detail` | `TEXT` | `NULL` | |
| `sent_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `sync_seq` | `BIGINT` | `NOT NULL` | Assigned automatically by `enforce_user_sync_seq()` trigger |

**Indexes:** `(user_id, sent_at DESC)`, `(reminder_id, sent_at DESC)`, `(user_id, sync_seq)`

#### 15. `activity_logs` (Module 9 — Activity Timeline)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `action_type` | `TEXT` | `NOT NULL` | Searchable meaningful event type |
| `entity_type` | `TEXT` | `NULL` | Soft reference (history survives purges) |
| `entity_id` | `UUID` | `NULL` | |
| `summary` | `TEXT` | `NOT NULL` | Searchable human-readable summary |
| `metadata_json` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Structured event data |
| `study_minutes` | `INTEGER` | `NULL CHECK (study_minutes IS NULL OR study_minutes >= 0)` | Optional |
| `occurred_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `sync_seq` | `BIGINT` | `NOT NULL` | Assigned automatically by `enforce_user_sync_seq()` trigger |

**Indexes:** `(user_id, occurred_at DESC)`, `(user_id, entity_type, entity_id)`, `(user_id, sync_seq)`

---

### 3.4 Hybrid Many-to-Many Relationship Tables (7 Tables — All UUID PKs!)

> **Unlink/Relink Fix:** Every join table uses a **`UUID` primary key (`id`)** plus a **partial unique index `WHERE deleted_at IS NULL`**.  
> You can link → unlink (`deleted_at = now()`) → relink the exact same pair later with **zero PK collisions**, and every transition syncs cleanly across offline devices!  
> Every FK below is a **composite FK** `(user_id, <fk_col>) REFERENCES <parent>(user_id, id) ON DELETE CASCADE`—so deleting the join link on purge **never** deletes either linked entity.

Every join table also includes: `user_id`, `version`, `sync_seq` *(NO default)*, `created_at`, `updated_at`, `deleted_at`.

| # | Table | PK | Composite Foreign Keys (`ON DELETE CASCADE`) | Active Partial Unique Index (`WHERE deleted_at IS NULL`) | Extra Columns |
|---|---|---|---|---|---|
| 16 | `track_resources` | `id UUID` | `(user_id, track_id)` → `learning_tracks`, `(user_id, resource_id)` → `learning_resources` | `(user_id, track_id, resource_id)` | `sort_order INT DEFAULT 0` |
| 17 | `track_conversations` | `id UUID` | `(user_id, track_id)` → `learning_tracks`, `(user_id, conversation_id)` → `ai_conversations` | `(user_id, track_id, conversation_id)` | — |
| 18 | `track_projects` | `id UUID` | `(user_id, track_id)` → `learning_tracks`, `(user_id, project_id)` → `projects` | `(user_id, track_id, project_id)` | — |
| 19 | `project_resources` | `id UUID` | `(user_id, project_id)` → `projects`, `(user_id, resource_id)` → `learning_resources` | `(user_id, project_id, resource_id)` | — |
| 20 | `project_conversations` | `id UUID` | `(user_id, project_id)` → `projects`, `(user_id, conversation_id)` → `ai_conversations` | `(user_id, project_id, conversation_id)` | — |
| 21 | `resource_accounts` | `id UUID` | `(user_id, resource_id)` → `learning_resources`, `(user_id, account_id)` → `accounts` | `(user_id, resource_id, account_id)` | — |

#### 22. `task_links` (Strict Typed Multi-Entity Links for Daily Tasks)
- `id UUID PK`, `user_id UUID NOT NULL`
- `task_id UUID NOT NULL` — composite FK `(user_id, task_id) → tasks(user_id, id) ON DELETE CASCADE`
- Nullable target columns (each with composite FK `(user_id, <col>) → <target>(user_id, id) ON DELETE CASCADE`):
  `resource_id`, `project_id`, `track_id`, `conversation_id`, `topic_id`
- `CHECK (num_nonnulls(resource_id, project_id, track_id, conversation_id, topic_id) = 1)`
- Five partial unique indexes `(user_id, task_id, <col>) WHERE <col> IS NOT NULL AND deleted_at IS NULL`
- Standard mutable sync columns (`version`, `sync_seq` *NO default*, `created_at`, `updated_at`, `deleted_at`)

---

### 3.5 Recovery & Offline Sync Tables (4 Tables)

#### 23. `deleted_items` (Module 13 — Server-Managed Pull-Only Recycle Bin Index)
> **Explicit Sync Model:** `deleted_items` is **NOT** a client-editable mutable entity. Clients push soft-delete/restore on the **target entity**; the server atomically upserts/deletes this index row (trigger assigns `sync_seq`). On restore or permanent purge, the server deletes this row and emits a `sync_tombstones` row with `entity_type = 'deleted_items'` so other devices remove it locally. **`deleted_at` here records when the target record entered the Recycle Bin** — it is NOT a soft-delete flag on this index row. No `version` column and no conflict resolution apply to `deleted_items`.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `entity_type` | `TEXT` | `NOT NULL` | `account` \| `learning_track` \| `roadmap_topic` \| `learning_resource` \| `ai_conversation` \| `project` \| `task` \| `reminder` \| `weekly_review` \| `focus_session` |
| `entity_id` | `UUID` | `NOT NULL` | Root deleted record ID |
| `display_title` | `TEXT` | `NOT NULL` | |
| `snapshot_json` | `JSONB` | `NOT NULL` | Includes grouped child topic hierarchy (for `learning_track`) & link metadata for clean restoration |
| `deleted_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | When the target entered the Recycle Bin |
| `purge_after` | `TIMESTAMPTZ` | `NOT NULL` | `deleted_at + user.recycle_bin_retention_days` |
| `sync_seq` | `BIGINT` | `NOT NULL` | Assigned automatically by `enforce_user_sync_seq()` trigger |

**Constraints:** `UNIQUE (user_id, entity_type, entity_id)`  
**Indexes:** `(user_id, purge_after)`, `(user_id, deleted_at DESC)`, `(user_id, sync_seq)`

#### 24. `sync_operations` (Server-Side Idempotency Ledger — Excluded from Backups)
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `device_id` | `UUID` | `NOT NULL` | |
| `idempotency_key` | `UUID` | `NOT NULL` | Client mutation key (`K1`) or conflict-resolution key (`K2`) |
| `entity_type` | `TEXT` | `NOT NULL` | |
| `entity_id` | `UUID` | `NOT NULL` | |
| `operation_type` | `TEXT` | `NOT NULL` | `create` \| `update` \| `delete` \| `restore` \| `resolve_conflict` |
| `base_version` | `INTEGER` | `NULL` | `NULL` for `create`; `V_srv` for `resolve_conflict` |
| `resulting_version` | `INTEGER` | `NULL` | New server version when applied |
| `result_status` | `TEXT` | `NOT NULL` | `applied` \| `conflict` \| `rejected` \| `already_resolved` |
| `response_payload` | `JSONB` | `NOT NULL` | Returned verbatim on duplicate retry |
| `processed_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

**Constraints:** `UNIQUE (user_id, idempotency_key)`, `CHECK (operation_type IN ('create','update','delete','restore','resolve_conflict'))`, `CHECK (result_status IN ('applied','conflict','rejected','already_resolved'))`  
**Indexes:** `(user_id, processed_at DESC)`

#### 25. `sync_conflicts` (Authoritative Conflict Audit — Cached Locally in Dexie by `id`)
> **Dual-Record `K2` Rule:** When `POST /api/sync/conflicts/{id}/resolve` executes with new key `K2`, `K2` is recorded inside the **same transaction** in **both** `sync_operations` (`operation_type = 'resolve_conflict'`, `idempotency_key = K2`) **and** `sync_conflicts.resolution_idempotency_key = K2`. Duplicate `K2` retries return the cached `response_payload` from `sync_operations` and never apply twice. If `C1` becomes stale before resolution, `C1` is marked `status = 'resolved'`, `resolution = 'superseded'`, `resolution_idempotency_key = K2`, and a new open conflict `C2` is inserted. Clients refresh their Dexie cache via `GET /api/sync/conflicts?status=open` after each sync cycle so conflicts resolved on another device do not stay stuck open locally.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | Authoritative `conflict_id` |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `device_id` | `UUID` | `NOT NULL` | |
| `idempotency_key` | `UUID` | `NOT NULL` | Original conflicting op key (`K1`) |
| `resolution_idempotency_key` | `UUID` | `NULL UNIQUE` | Resolution op key (`K2`) once resolved |
| `entity_type` | `TEXT` | `NOT NULL` | |
| `entity_id` | `UUID` | `NOT NULL` | |
| `local_base_version` | `INTEGER` | `NOT NULL` | |
| `server_version` | `INTEGER` | `NOT NULL` | |
| `local_payload` | `JSONB` | `NOT NULL` | Full local record submitted |
| `server_payload` | `JSONB` | `NOT NULL` | Current server record |
| `status` | `TEXT` | `NOT NULL DEFAULT 'open'` | `open` \| `resolved` |
| `resolution` | `TEXT` | `NULL` | `keep_local` \| `keep_server` \| `manual_merge` \| `superseded` |
| `detected_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |
| `resolved_at` | `TIMESTAMPTZ` | `NULL` | |

**Indexes:** `(user_id, status, detected_at DESC)`

#### 26. `sync_tombstones` (Permanent-Purge Event Ledger — Excluded from Backups)
Populated **exclusively by the PostgreSQL `AFTER DELETE` trigger `record_sync_tombstone()`** on all 10 mutable entity tables, all 7 join tables, and `deleted_items` (including `ON DELETE CASCADE` deletes). Application code never inserts into this table directly, preventing duplicates.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `UUID` | `PK DEFAULT gen_random_uuid()` | |
| `user_id` | `UUID` | `NOT NULL FK -> users(id) ON DELETE CASCADE` | |
| `entity_type` | `TEXT` | `NOT NULL` | Entity or join table name |
| `entity_id` | `UUID` | `NOT NULL` | UUID of permanently purged row |
| `deleted_version` | `INTEGER` | `NULL` | Last known version before purge |
| `sync_seq` | `BIGINT` | `NOT NULL` | Assigned automatically by `enforce_user_sync_seq()` trigger |
| `purged_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | |

**Indexes:** `(user_id, sync_seq)` *(Client consumes all tombstones with `sync_seq > cursor` inside `GET /api/sync/pull`, deletes matching local IndexedDB records, and only then advances `last_pull_cursor`.)*

---

## 4. Safe Deletion & Restoration Behavior Matrix

| Deleted Entity | Soft-Delete (Recycle Bin) | Effect on Linked Records | Permanent Purge (Atomic Transaction) | Restore Behavior |
|---|---|---|---|---|
| **Learning Track** *(Single Deletion Group)* | Sets `deleted_at` on the **track AND all its active child `roadmap_topics`** in one transaction. Creates **ONE** `deleted_items` entry for the track containing the grouped topic IDs + exact original `parent_topic_id` hierarchy in `snapshot_json` (no duplicate topic clutter in Recycle Bin). | Linked `learning_resources`, `ai_conversations`, `projects`, and `tasks` remain **100% untouched & active**. | After explicit warning showing topic count: removes join rows (`track_resources`, `track_conversations`, `track_projects`, `task_links`), deletes child `roadmap_topics` (emitting `sync_tombstones`), then deletes track (emitting `sync_tombstone`). Linked resources/projects/chats **survive**. | Restores track + its grouped topics together with original UUIDs & parent-child hierarchy (idempotent, zero duplicates). Surviving link rows become visible again. |
| **Roadmap Topic** *(Individual Topic)* | Sets `deleted_at` on the topic; stores original `parent_topic_id` in `deleted_items.snapshot_json`. | Child subtopics stay intact (hidden/shown under track warning). | **Explicit reparenting transaction** (does NOT rely on `ON DELETE SET NULL`): `1)` Find topic's `parent_topic_id = G` (grandparent or `NULL`). `2)` `UPDATE roadmap_topics SET parent_topic_id = G, version = version + 1 WHERE user_id = :u AND parent_topic_id = :topic_id` *(trigger assigns fresh `sync_seq` under advisory lock)*. `3)` Hard-delete topic + emit `sync_tombstone`. `task_links` pointing to topic cascade-delete. | Restores topic into its active parent track with original `parent_topic_id` (if grandparent/parent still active, else root `NULL`). |
| **Account** | Sets `deleted_at`; adds to `deleted_items`. | Linked `ai_conversations` and `learning_resources` remain **untouched**. | Composite `ON DELETE SET NULL (account_id)` clears `ai_conversations.account_id`; deletes `resource_accounts` join rows (+ tombstones). **Zero conversations/resources deleted.** | Restores account; links re-associate if still present. |
| **Learning Resource / AI Conversation / Project / Task** | Sets `deleted_at`; adds to `deleted_items`. | All other linked entities remain **untouched**. | Deletes relevant join rows (+ tombstones); sets nullable refs (`reminders`, `focus_sessions`) to `NULL` via column-list `ON DELETE SET NULL (<col>)`. Emits `sync_tombstone`. | Restores record + surviving links. |
| **Reminder** | Sets `deleted_at`; adds to `deleted_items`. | Linked task/resource untouched. | `notification_logs.reminder_id` set to `NULL` via column-list FK; emits `sync_tombstone`. | Restores reminder; if `remind_at` is in the past, marks status `missed` instead of spamming. |
| **Weekly Review / Focus Session** | Sets `deleted_at`; adds to `deleted_items`. | Underlying data untouched. | Hard-deletes row + emits `sync_tombstone`. | Restores row cleanly. |

**Cross-Device Edge Cases:**
- *Restore → Delete again:* Works seamlessly; each step increments `version` and `sync_seq` and updates `deleted_items`.
- *Edited offline on Phone while Purged on Laptop:* When Phone pulls the `sync_tombstone`, it detects the pending local outbox edit for that purged UUID and warns the user rather than silently dropping their unsynced notes.

---

## 5. Universal Search Coverage (Module 11)

All **11 searchable content modules** are covered in both PostgreSQL (`ILIKE`, parameterized) and offline IndexedDB search:

| Module | Table | Searchable Fields |
|---|---|---|
| Learning Resources | `learning_resources` | `title`, `category`, `creator_platform`, `resume_point`, `notes`, `next_action` |
| AI Conversations | `ai_conversations` | `title`, `platform`, `platform_other_name`, `category`, `last_discussed_topic`, `notes`, `next_action` |
| Accounts | `accounts` | `service_name`, `registered_email`, `category`, `purpose_label`, `notes` |
| Projects | `projects` | `title`, `description`, `technologies` array text, `pending_features`, `next_development_task`, `notes` |
| Learning Tracks | `learning_tracks` | `title`, `description` |
| Roadmap Topics | `roadmap_topics` | `title`, `description`, `notes`, `next_action` |
| Daily Tasks | `tasks` | `title`, `description`, `notes` |
| Reminders | `reminders` | `title`, `message` |
| Activity Timeline | `activity_logs` | `summary`, `action_type` |
| Weekly Reviews | `weekly_reviews` | `wins_notes`, `blockers_notes`, `next_week_focus` |
| Focus Sessions | `focus_sessions` | `objective`, `session_notes` |

> **Performance Note:** Standard B-tree indexes do **not** generally accelerate leading-wildcard `%substring%` `ILIKE` searches. Our target is `< 50 ms` for a single-user dataset (hundreds to a few thousand rows), to be **benchmarked** in Phase 3—not assumed as a guarantee. If needed later, PostgreSQL `pg_trgm` GIN indexes or `tsvector` full-text indexes can be added with zero API changes.

---

## 6. Backup & Restore Rules (Module 13)

### 6.1 What Is Included vs. Excluded in Full JSON Backups
- **Included:**
  - Envelope: `schema_version`, `exported_at`, `app_version`, `user_timezone`.
  - **All active AND soft-deleted records** across all 10 mutable entity tables.
  - **All 7 join tables** preserving their exact UUID `id` values (including soft-deleted unlink rows if desired for fidelity).
  - **Append-only streams:** `activity_logs` and `notification_logs`.
  - **`deleted_items` snapshots** (so Recycle Bin contents & grouped topic hierarchies survive backup/restore).
  - User non-secret preferences (`timezone`, `weekly_review_day`, `recycle_bin_retention_days`, `notification_prefs`).
- **Strictly Excluded:**
  - `users.google_sub` & `users.email` (never overwrite or import another user's identity!).
  - `user_sessions` (active auth sessions / hashes).
  - `push_subscriptions` (device-specific VAPID keys/endpoints).
  - `sync_operations`, `sync_conflicts`, `sync_tombstones` (ephemeral transport state).

### 6.2 Safe Restoration Protocol (Atomic & Ordered)
1. **Validate first (read-only):** Verify `schema_version`, required keys, UUID syntax, enum values, `progress_percent` `0–100`, URL schemes, and internal FK consistency **before touching the DB**.
2. **Preserve existing identity:** Always map restored records onto `current_user.id` (the currently authenticated `ALLOWED_GOOGLE_SUB`). Never import a foreign `user_id` or `google_sub`.
3. **Single DB Transaction with Per-User Advisory Lock:**
   - Insert/upsert in **safe topological order**:
     1. User preferences (`users`)
     2. `accounts`
     3. `learning_tracks`
     4. `roadmap_topics` (roots first, then children by depth)
     5. `learning_resources`
     6. `ai_conversations`
     7. `projects`
     8. `tasks`
     9. `reminders`
     10. `weekly_reviews`
     11. `focus_sessions`
     12. All 7 join tables (`track_resources`, `track_conversations`, `track_projects`, `project_resources`, `project_conversations`, `resource_accounts`, `task_links`)
     13. `activity_logs` and `notification_logs`
     14. `deleted_items`
4. **Fresh Sync Metadata:** **Never** blindly restore old `sync_seq` values. The `enforce_user_sync_seq()` PostgreSQL trigger automatically assigns fresh serialized `sync_seq` values for every restored row (incrementing `version` on conflict-safe merge) and clears stale `sync_conflicts`/`sync_operations`. Connected clients reset or pull cleanly from cursor `0` / updated cursor so every device converges to the exact restored state.
5. **Modes:** Default **Merge/Upsert** (safe); **Replace Workspace** requires explicit confirmation and prompts a pre-restore backup download first.
6. **CSV Exports:** Supported for flat tables (`learning_resources`, `ai_conversations`, `accounts`, `projects`, `tasks`, `roadmap_topics`, `activity_logs`, `reminders`, `focus_sessions`).

---

## 7. Draft v1.5 Change Summary & Verification Gates

### Changes Applied in Draft v1.5
1. **Explicit PostgreSQL schema `USAGE` permission:** Added `GRANT USAGE, CREATE ON SCHEMA public TO mlh_migrator;` and `GRANT USAGE ON SCHEMA public TO mlh_app;`, explaining `USAGE` vs. `CREATE`.
2. **Immutable Google identity protection:** Changed `users` grant to column-level `UPDATE` excluding `id`, `google_sub`, and `created_at` (while keeping initial `INSERT` and profile/preference updates working). Noted optional defense-in-depth `BEFORE UPDATE` trigger.
3. **Unambiguous permission hardening:** Added `ALTER DEFAULT PRIVILEGES ... REVOKE ALL ... FROM PUBLIC` for tables, sequences, and functions alongside existing `SECURITY DEFINER` and append-only protections.

### Remaining Verification Gates (No Tests Executed Yet)
- No application code or database exists yet, so **no database tests have been run**.
- Phase 1: Confirm Alembic creates triggers, `mlh_migrator` ownership, schema `USAGE`, column-level `users` grants, and least-privilege grants properly (rejecting `UPDATE` on `users.google_sub`/`users.id`, direct writes to `sync_tombstones`, and `UPDATE`/`DELETE` on append-only logs).
- Phase 4: Mandatory two-connection `pytest` tests verifying (a) a write committing while a `READ COMMITTED` pull waits on `pg_advisory_xact_lock_shared` is never skipped, and (b) `AFTER DELETE` cascaded join deletions emit tombstones via `SECURITY DEFINER` under `mlh_app`.
