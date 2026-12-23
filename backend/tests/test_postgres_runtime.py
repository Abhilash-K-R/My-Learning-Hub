"""Live PostgreSQL 17 runtime validation suite (runs as least-privilege `mlh_app`).

Uses `MIGRATION_DATABASE_URL` (`mlh_migrator`) ONLY for tearing down test users,
because `mlh_app` rightly has no `DELETE` permission on `users`.
"""
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors as pg_errors

from app.config import get_settings

EXPECTED_APP_TABLES = {
    "users",
    "user_sessions",
    "push_subscriptions",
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
    "notification_logs",
    "activity_logs",
    "track_resources",
    "track_conversations",
    "track_projects",
    "project_resources",
    "project_conversations",
    "resource_accounts",
    "task_links",
    "deleted_items",
    "sync_operations",
    "sync_conflicts",
    "sync_tombstones",
}


def _to_psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture(scope="module")
def app_dsn() -> str:
    url = get_settings().database_url
    if not url:
        pytest.skip("DATABASE_URL not configured")
    return _to_psycopg_dsn(url)


@pytest.fixture(scope="module")
def migrator_dsn() -> str:
    url = get_settings().migration_database_url
    if not url:
        pytest.skip("MIGRATION_DATABASE_URL not configured")
    return _to_psycopg_dsn(url)


@pytest.fixture()
def test_users(app_dsn: str, migrator_dsn: str):
    """Create two isolated users for ownership tests; clean up as `mlh_migrator`."""
    u1, u2 = uuid4(), uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.users (id, google_sub, email, full_name) VALUES (%s, %s, %s, %s)",
            (u1, f"sub-test-{u1}", "u1@example.test", "User One"),
        )
        conn.execute(
            "INSERT INTO public.users (id, google_sub, email, full_name) VALUES (%s, %s, %s, %s)",
            (u2, f"sub-test-{u2}", "u2@example.test", "User Two"),
        )
    yield u1, u2
    with psycopg.connect(migrator_dsn, autocommit=True) as conn:
        conn.execute("DELETE FROM public.users WHERE id IN (%s, %s)", (u1, u2))


def test_all_26_tables_exist(app_dsn: str) -> None:
    with psycopg.connect(app_dsn) as conn:
        rows = conn.execute(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public' AND tablename <> 'alembic_version'
            """
        ).fetchall()
    actual = {r[0] for r in rows}
    assert len(actual) == 26
    assert actual == EXPECTED_APP_TABLES


def test_mlh_app_cannot_create_objects_or_set_role_migrator(app_dsn: str) -> None:
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        # Schema USAGE must work (checked via SELECT)
        conn.execute("SELECT COUNT(*) FROM public.users").fetchone()

        # Cannot switch to mlh_migrator
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("SET ROLE mlh_migrator")

        # Cannot create tables in public schema
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("CREATE TABLE public.should_fail (id int)")

        # Cannot disable triggers on a table
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("ALTER TABLE public.accounts DISABLE TRIGGER ALL")


def test_users_immutable_identity_and_profile_updates(app_dsn: str, test_users) -> None:
    u1, _ = test_users
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        # Immutable columns must fail
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE public.users SET google_sub = 'hacked' WHERE id = %s", (u1,))

        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE public.users SET id = %s WHERE id = %s", (uuid4(), u1))

        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute(
                "UPDATE public.users SET created_at = %s WHERE id = %s",
                (datetime.now(timezone.utc), u1),
            )

        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("DELETE FROM public.users WHERE id = %s", (u1,))

        # Legitimate profile update must succeed
        conn.execute(
            "UPDATE public.users SET full_name = %s, timezone = %s WHERE id = %s",
            ("Updated Name", "Asia/Kolkata", u1),
        )
        name = conn.execute(
            "SELECT full_name FROM public.users WHERE id = %s", (u1,)
        ).fetchone()[0]
        assert name == "Updated Name"


def test_composite_ownership_fks_reject_cross_user_refs(app_dsn: str, test_users) -> None:
    u1, u2 = test_users
    acc_u2 = uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO public.accounts (id, user_id, service_name, registered_email, category, sync_seq)
            VALUES (%s, %s, 'ChatGPT', 'u2@example.test', 'ai', 0)
            """,
            (acc_u2, u2),
        )
        # User 1 trying to reference User 2's account must fail
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO public.ai_conversations (id, user_id, account_id, title, platform, sync_seq)
                VALUES (%s, %s, %s, 'Cross-user chat', 'chatgpt', 0)
                """,
                (uuid4(), u1, acc_u2),
            )


def test_roadmap_same_track_parent_fk(app_dsn: str, test_users) -> None:
    u1, _ = test_users
    t_python, t_java = uuid4(), uuid4()
    py_root, java_root = uuid4(), uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.learning_tracks (id, user_id, title, sync_seq) VALUES (%s, %s, 'Python', 0)",
            (t_python, u1),
        )
        conn.execute(
            "INSERT INTO public.learning_tracks (id, user_id, title, sync_seq) VALUES (%s, %s, 'Java', 0)",
            (t_java, u1),
        )
        conn.execute(
            "INSERT INTO public.roadmap_topics (id, user_id, track_id, title, sync_seq) VALUES (%s, %s, %s, 'Py Root', 0)",
            (py_root, u1, t_python),
        )
        conn.execute(
            "INSERT INTO public.roadmap_topics (id, user_id, track_id, title, sync_seq) VALUES (%s, %s, %s, 'Java Root', 0)",
            (java_root, u1, t_java),
        )
        # Same-track child succeeds
        conn.execute(
            """
            INSERT INTO public.roadmap_topics (id, user_id, track_id, parent_topic_id, title, sync_seq)
            VALUES (%s, %s, %s, %s, 'Functions', 0)
            """,
            (uuid4(), u1, t_python, py_root),
        )
        # Cross-track parent must fail!
        with pytest.raises(pg_errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO public.roadmap_topics (id, user_id, track_id, parent_topic_id, title, sync_seq)
                VALUES (%s, %s, %s, %s, 'Illegal Cross Track', 0)
                """,
                (uuid4(), u1, t_python, java_root),
            )


def test_progress_checks_and_unique_accounts(app_dsn: str, test_users) -> None:
    u1, _ = test_users
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        # Progress CHECK (0..100)
        for bad in (-1, 101):
            with pytest.raises(pg_errors.CheckViolation):
                conn.execute(
                    """
                    INSERT INTO public.learning_resources (id, user_id, title, progress_percent, sync_seq)
                    VALUES (%s, %s, 'Bad Progress', %s, 0)
                    """,
                    (uuid4(), u1, bad),
                )

        # Case-insensitive & trimmed unique accounts
        conn.execute(
            """
            INSERT INTO public.accounts (id, user_id, service_name, registered_email, category, sync_seq)
            VALUES (%s, %s, 'ChatGPT', 'me@example.test', 'ai', 0)
            """,
            (uuid4(), u1),
        )
        # Different email same service -> OK
        conn.execute(
            """
            INSERT INTO public.accounts (id, user_id, service_name, registered_email, category, sync_seq)
            VALUES (%s, %s, 'ChatGPT', 'alt@example.test', 'ai', 0)
            """,
            (uuid4(), u1),
        )
        # Different service same email -> OK
        conn.execute(
            """
            INSERT INTO public.accounts (id, user_id, service_name, registered_email, category, sync_seq)
            VALUES (%s, %s, 'GitHub', 'me@example.test', 'code', 0)
            """,
            (uuid4(), u1),
        )
        # Duplicate differing only in case & whitespace -> FAIL
        with pytest.raises(pg_errors.UniqueViolation):
            conn.execute(
                """
                INSERT INTO public.accounts (id, user_id, service_name, registered_email, category, sync_seq)
                VALUES (%s, %s, '  chatgpt  ', ' ME@EXAMPLE.TEST ', 'ai', 0)
                """,
                (uuid4(), u1),
            )


def test_join_unlink_and_relink_with_uuid_pk(app_dsn: str, test_users) -> None:
    u1, _ = test_users
    tr_id, res_id = uuid4(), uuid4()
    link1, link2 = uuid4(), uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.learning_tracks (id, user_id, title, sync_seq) VALUES (%s, %s, 'FastAPI', 0)",
            (tr_id, u1),
        )
        conn.execute(
            "INSERT INTO public.learning_resources (id, user_id, title, sync_seq) VALUES (%s, %s, 'Docs', 0)",
            (res_id, u1),
        )
        conn.execute(
            "INSERT INTO public.track_resources (id, user_id, track_id, resource_id, sync_seq) VALUES (%s, %s, %s, %s, 0)",
            (link1, u1, tr_id, res_id),
        )
        # Soft-unlink
        conn.execute(
            "UPDATE public.track_resources SET deleted_at = now(), version = version + 1 WHERE id = %s",
            (link1,),
        )
        # Relink same pair with NEW UUID PK -> succeeds!
        conn.execute(
            "INSERT INTO public.track_resources (id, user_id, track_id, resource_id, sync_seq) VALUES (%s, %s, %s, %s, 0)",
            (link2, u1, tr_id, res_id),
        )


def test_tombstones_direct_write_blocked_and_cascade_emits_tombstones(
    app_dsn: str, test_users
) -> None:
    u1, _ = test_users
    proj_id, res_id, join_id = uuid4(), uuid4(), uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        # mlh_app CANNOT directly INSERT, UPDATE, or DELETE sync_tombstones
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO public.sync_tombstones (user_id, entity_type, entity_id, sync_seq) VALUES (%s, 'fake', %s, 0)",
                (u1, uuid4()),
            )
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("UPDATE public.sync_tombstones SET entity_type = 'tampered' WHERE user_id = %s", (u1,))
        with pytest.raises(pg_errors.InsufficientPrivilege):
            conn.execute("DELETE FROM public.sync_tombstones WHERE user_id = %s", (u1,))

        # Create project + resource + link
        conn.execute(
            "INSERT INTO public.projects (id, user_id, title, sync_seq) VALUES (%s, %s, 'HQMS', 0)",
            (proj_id, u1),
        )
        conn.execute(
            "INSERT INTO public.learning_resources (id, user_id, title, sync_seq) VALUES (%s, %s, 'FastAPI Tutorial', 0)",
            (res_id, u1),
        )
        conn.execute(
            "INSERT INTO public.project_resources (id, user_id, project_id, resource_id, sync_seq) VALUES (%s, %s, %s, %s, 0)",
            (join_id, u1, proj_id, res_id),
        )

        # Hard-delete project -> cascades project_resources AND emits BOTH tombstones via SECURITY DEFINER!
        conn.execute("DELETE FROM public.projects WHERE id = %s", (proj_id,))

        # Linked resource MUST still exist!
        still_there = conn.execute(
            "SELECT COUNT(*) FROM public.learning_resources WHERE id = %s", (res_id,)
        ).fetchone()[0]
        assert still_there == 1

        tombstones = conn.execute(
            """
            SELECT entity_type, entity_id, deleted_version, sync_seq
            FROM public.sync_tombstones
            WHERE user_id = %s AND entity_id IN (%s, %s)
            """,
            (u1, proj_id, join_id),
        ).fetchall()
        found = {(r[0], r[1]): (r[2], r[3]) for r in tombstones}
        assert ("projects", proj_id) in found
        assert ("project_resources", join_id) in found
        assert found[("projects", proj_id)][0] == 1
        assert found[("projects", proj_id)][1] > 0
        assert found[("project_resources", join_id)][1] > 0


def test_append_only_logs_and_owner_set_null_on_reminder_purge(
    app_dsn: str, test_users
) -> None:
    u1, _ = test_users
    rem_id, nlog_id, alog_id = uuid4(), uuid4(), uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.reminders (id, user_id, title, remind_at, sync_seq) VALUES (%s, %s, 'Study', now(), 0)",
            (rem_id, u1),
        )
        conn.execute(
            """
            INSERT INTO public.notification_logs (id, user_id, reminder_id, channel, delivery_status, sync_seq)
            VALUES (%s, %s, %s, 'in_app', 'displayed', 0)
            """,
            (nlog_id, u1, rem_id),
        )
        conn.execute(
            """
            INSERT INTO public.activity_logs (id, user_id, action_type, summary, sync_seq)
            VALUES (%s, %s, 'resource_added', 'Added Python course', 0)
            """,
            (alog_id, u1),
        )

        # Runtime cannot UPDATE or DELETE append-only logs
        for stmt, param in [
            ("UPDATE public.notification_logs SET delivery_status = 'failed' WHERE id = %s", nlog_id),
            ("DELETE FROM public.notification_logs WHERE id = %s", nlog_id),
            ("UPDATE public.activity_logs SET summary = 'edited' WHERE id = %s", alog_id),
            ("DELETE FROM public.activity_logs WHERE id = %s", alog_id),
        ]:
            with pytest.raises(pg_errors.InsufficientPrivilege):
                conn.execute(stmt, (param,))

        # Purging reminder still works cleanly via owner-executed ON DELETE SET NULL (reminder_id)
        conn.execute("DELETE FROM public.reminders WHERE id = %s", (rem_id,))
        rem_after = conn.execute(
            "SELECT reminder_id FROM public.notification_logs WHERE id = %s", (nlog_id,)
        ).fetchone()[0]
        assert rem_after is None


def test_sync_seq_trigger_on_insert_and_update(app_dsn: str, test_users) -> None:
    u1, u2 = test_users
    res_id = uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.learning_resources (id, user_id, title, sync_seq) VALUES (%s, %s, 'v1', 0)",
            (res_id, u1),
        )
        seq1 = conn.execute(
            "SELECT sync_seq FROM public.learning_resources WHERE id = %s", (res_id,)
        ).fetchone()[0]
        assert seq1 > 0

        # Raw UPDATE that omits sync_seq MUST still bump sync_seq!
        conn.execute(
            "UPDATE public.learning_resources SET title = 'v2' WHERE id = %s", (res_id,)
        )
        seq2 = conn.execute(
            "SELECT sync_seq FROM public.learning_resources WHERE id = %s", (res_id,)
        ).fetchone()[0]
        assert seq2 > seq1

        # Trigger forbids changing user_id
        with pytest.raises(pg_errors.RaiseException):
            conn.execute(
                "UPDATE public.learning_resources SET user_id = %s WHERE id = %s", (u2, res_id)
            )


def test_read_committed_two_connection_pull_waits_for_write(
    app_dsn: str, test_users
) -> None:
    u1, _ = test_users
    res_id = uuid4()
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO public.learning_resources (id, user_id, title, sync_seq) VALUES (%s, %s, 'initial', 0)",
            (res_id, u1),
        )
        cursor_before = conn.execute(
            "SELECT sync_seq FROM public.learning_resources WHERE id = %s", (res_id,)
        ).fetchone()[0]

    writer_locked = threading.Event()
    pull_started = threading.Event()
    pull_rows: list = []
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            with psycopg.connect(app_dsn, autocommit=False) as wconn:
                wconn.execute(
                    "UPDATE public.learning_resources SET title = 'updated-concurrent' WHERE id = %s",
                    (res_id,),
                )
                # Hold exclusive advisory lock briefly so pull must wait!
                writer_locked.set()
                pull_started.wait(timeout=5)
                time.sleep(0.3)
                wconn.commit()
        except BaseException as exc:
            errors.append(exc)

    def puller() -> None:
        try:
            writer_locked.wait(timeout=5)
            with psycopg.connect(app_dsn, autocommit=False) as rconn:
                rconn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                pull_started.set()
                rconn.execute(
                    "SELECT pg_catalog.pg_advisory_xact_lock_shared(pg_catalog.hashtextextended(%s, 0))",
                    (str(u1),),
                )
                rows = rconn.execute(
                    """
                    SELECT id, title, sync_seq
                    FROM public.learning_resources
                    WHERE user_id = %s AND sync_seq > %s
                    ORDER BY sync_seq ASC
                    """,
                    (u1, cursor_before),
                ).fetchall()
                pull_rows.extend(rows)
                rconn.commit()
        except BaseException as exc:
            errors.append(exc)

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=puller)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert not errors, f"Concurrency test errors: {errors}"
    assert len(pull_rows) == 1
    assert pull_rows[0][0] == res_id
    assert pull_rows[0][1] == "updated-concurrent"
    assert pull_rows[0][2] > cursor_before
