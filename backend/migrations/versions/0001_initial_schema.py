"""Initial schema: 26 tables, composite ownership FKs, triggers, tombstones & grants.

Aligned strictly to locked docs/DATABASE.md Draft v1.5.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-23
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy.schema import CreateTable

from app.models import Base

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 10 mutable entity tables + 7 join tables + deleted_items (18 tables)
MUTABLE_AND_INDEX_TABLES: tuple[str, ...] = (
    "accounts",
    "learning_tracks",
    "roadmap_topics",
    "learning_resources",
    "ai_conversations",
    "projects",
    "tasks",
    "reminders",
    "weekly_reviews",
    "focus_sessions",
    "track_resources",
    "track_conversations",
    "track_projects",
    "project_resources",
    "project_conversations",
    "resource_accounts",
    "task_links",
    "deleted_items",
)

# Append-only streams + tombstone ledger (BEFORE INSERT sequence trigger only)
INSERT_ONLY_SEQ_TABLES: tuple[str, ...] = (
    "activity_logs",
    "notification_logs",
    "sync_tombstones",
)

# Tables with PG15+ column-list ON DELETE SET NULL (<fk_col>) composite FKs
COLUMN_LIST_SET_NULL_FKS: tuple[tuple[str, str, str, str], ...] = (
    ("ai_conversations", "fk_ai_conversations_user_account", "account_id", "accounts"),
    ("reminders", "fk_reminders_user_task", "task_id", "tasks"),
    ("reminders", "fk_reminders_user_resource", "resource_id", "learning_resources"),
    ("focus_sessions", "fk_focus_sessions_user_resource", "resource_id", "learning_resources"),
    ("focus_sessions", "fk_focus_sessions_user_task", "task_id", "tasks"),
    ("notification_logs", "fk_notification_logs_user_reminder", "reminder_id", "reminders"),
)


def upgrade() -> None:
    # 1. Global monotonic sync sequence (assigned ONLY by trigger under advisory lock)
    op.execute(
        "CREATE SEQUENCE IF NOT EXISTS public.global_sync_seq AS BIGINT START WITH 1 INCREMENT BY 1"
    )

    # 2. Create all 26 tables in dependency order with their constraints & indexes
    bind = op.get_bind()
    dialect = bind.dialect
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        op.execute(ddl)
        for index in table.indexes:
            index.create(bind=bind, checkfirst=False)

    # 3. Upgrade nullable composite FKs to PostgreSQL 15+ column-list ON DELETE SET NULL (<col>)
    #    so purging a parent sets ONLY the nullable FK column to NULL while preserving user_id.
    for table_name, constraint_name, fk_col, ref_table in COLUMN_LIST_SET_NULL_FKS:
        op.execute(f"ALTER TABLE public.{table_name} DROP CONSTRAINT {constraint_name}")
        op.execute(
            f"ALTER TABLE public.{table_name} "
            f"ADD CONSTRAINT {constraint_name} "
            f"FOREIGN KEY (user_id, {fk_col}) "
            f"REFERENCES public.{ref_table} (user_id, id) "
            f"ON DELETE SET NULL ({fk_col})"
        )

    # 4. Trigger function: per-user exclusive advisory lock + monotonic sync_seq
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.enforce_user_sync_seq()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
          IF TG_OP = 'UPDATE' AND NEW.user_id IS DISTINCT FROM OLD.user_id THEN
            RAISE EXCEPTION 'Changing user_id on synced rows is forbidden';
          END IF;
          PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(NEW.user_id::text, 0));
          NEW.sync_seq := pg_catalog.nextval('public.global_sync_seq');
          RETURN NEW;
        END;
        $$
        """
    )

    # 5. Trigger function: SECURITY DEFINER hard-delete tombstones (covers direct + CASCADE deletes)
    op.execute(
        """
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
        $$
        """
    )

    # 6. Lock down trigger functions (never directly executable by PUBLIC)
    op.execute("REVOKE ALL ON FUNCTION public.enforce_user_sync_seq() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION public.record_sync_tombstone() FROM PUBLIC")

    # 7. Attach BEFORE INSERT OR UPDATE sync_seq + AFTER DELETE tombstone triggers (18 tables)
    for table_name in MUTABLE_AND_INDEX_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table_name}_sync_seq "
            f"BEFORE INSERT OR UPDATE ON public.{table_name} "
            f"FOR EACH ROW EXECUTE FUNCTION public.enforce_user_sync_seq()"
        )
        op.execute(
            f"CREATE TRIGGER trg_{table_name}_tombstone "
            f"AFTER DELETE ON public.{table_name} "
            f"FOR EACH ROW EXECUTE FUNCTION public.record_sync_tombstone()"
        )

    # 8. Attach BEFORE INSERT sync_seq triggers to streams & tombstones (3 tables)
    for table_name in INSERT_ONLY_SEQ_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table_name}_sync_seq "
            f"BEFORE INSERT ON public.{table_name} "
            f"FOR EACH ROW EXECUTE FUNCTION public.enforce_user_sync_seq()"
        )

    # 9. Role ownership, schema USAGE vs CREATE, default privileges & least-privilege grants.
    #    Applied automatically when `mlh_migrator` and `mlh_app` roles exist in PostgreSQL.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'mlh_migrator') THEN
            ALTER FUNCTION public.enforce_user_sync_seq() OWNER TO mlh_migrator;
            ALTER FUNCTION public.record_sync_tombstone() OWNER TO mlh_migrator;
            REVOKE ALL ON SCHEMA public FROM PUBLIC;
            GRANT USAGE, CREATE ON SCHEMA public TO mlh_migrator;

            ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
              REVOKE ALL ON TABLES FROM PUBLIC;
            ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
              REVOKE ALL ON SEQUENCES FROM PUBLIC;
            ALTER DEFAULT PRIVILEGES FOR ROLE mlh_migrator IN SCHEMA public
              REVOKE ALL ON FUNCTIONS FROM PUBLIC;
          END IF;

          IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'mlh_app') THEN
            GRANT USAGE ON SCHEMA public TO mlh_app;
            REVOKE CREATE ON SCHEMA public FROM mlh_app;
            GRANT USAGE, SELECT ON SEQUENCE public.global_sync_seq TO mlh_app;

            -- Identity: column-level UPDATE protects immutable id, google_sub, created_at
            REVOKE ALL ON TABLE public.users FROM mlh_app;
            GRANT SELECT, INSERT ON TABLE public.users TO mlh_app;
            GRANT UPDATE (
              email, full_name, avatar_url, timezone, weekly_review_day,
              recycle_bin_retention_days, notification_prefs, last_login_at, updated_at
            ) ON TABLE public.users TO mlh_app;

            -- Sessions & Push
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
              public.user_sessions,
              public.push_subscriptions
            TO mlh_app;

            -- 10 Mutable domain entities + 7 join tables + Recycle Bin index
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
              public.accounts,
              public.learning_tracks,
              public.roadmap_topics,
              public.learning_resources,
              public.ai_conversations,
              public.projects,
              public.tasks,
              public.reminders,
              public.weekly_reviews,
              public.focus_sessions,
              public.track_resources,
              public.track_conversations,
              public.track_projects,
              public.project_resources,
              public.project_conversations,
              public.resource_accounts,
              public.task_links,
              public.deleted_items
            TO mlh_app;

            -- Append-only streams & idempotency receipts (NO UPDATE, NO DELETE)
            REVOKE ALL ON TABLE
              public.activity_logs,
              public.notification_logs,
              public.sync_operations
            FROM mlh_app;
            GRANT SELECT, INSERT ON TABLE
              public.activity_logs,
              public.notification_logs,
              public.sync_operations
            TO mlh_app;

            -- Conflict audit (NO DELETE)
            REVOKE ALL ON TABLE public.sync_conflicts FROM mlh_app;
            GRANT SELECT, INSERT, UPDATE ON TABLE public.sync_conflicts TO mlh_app;

            -- Purge tombstones (SELECT ONLY — populated exclusively by SECURITY DEFINER trigger)
            REVOKE ALL ON TABLE public.sync_tombstones FROM mlh_app;
            GRANT SELECT ON TABLE public.sync_tombstones TO mlh_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    for table_name in reversed(INSERT_ONLY_SEQ_TABLES):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table_name}_sync_seq ON public.{table_name}")

    for table_name in reversed(MUTABLE_AND_INDEX_TABLES):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table_name}_tombstone ON public.{table_name}")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table_name}_sync_seq ON public.{table_name}")

    op.execute("DROP FUNCTION IF EXISTS public.record_sync_tombstone()")
    op.execute("DROP FUNCTION IF EXISTS public.enforce_user_sync_seq()")

    for table in reversed(Base.metadata.sorted_tables):
        op.drop_table(table.name)

    op.execute("DROP SEQUENCE IF EXISTS public.global_sync_seq")
