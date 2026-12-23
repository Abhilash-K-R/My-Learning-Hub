"""Phase 3 live PostgreSQL 17 sync engine test suite (runs as `mlh_app`).

Covers:
- Offline create/edit push & duplicate K1 replay
- Incremental READ COMMITTED pull & tombstone propagation
- Partial batch failure (one bad op does not roll back valid ops)
- Soft-delete / restore syncing `deleted_items` + tombstones
- Two-device conflict C1 creation
- Keep Local, Use Server, Merge Manually resolutions
- Duplicate K2 replay & already-resolved K3 response
- Stale-again resolution chaining (C1 -> superseded, new open C2)
- Concurrent write & pull under advisory locks
"""
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from app.auth.security import sha256_hex
from app.config import get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.models.identity import User, UserSession

TEST_FRONTEND_ORIGIN = "http://localhost:5173"


@pytest.fixture()
def sync_client():
    base = get_settings()
    if not base.database_url or not base.migration_database_url:
        pytest.skip("PostgreSQL env vars not configured")

    sub = f"sync-test-sub-{uuid4()}"
    raw_sess = f"sess-{uuid4()}"
    raw_csrf = f"csrf-{uuid4()}"
    device_a = uuid4()
    device_b = uuid4()

    settings = base.model_copy(
        update={
            "app_env": "development",
            "allowed_frontend_origin": TEST_FRONTEND_ORIGIN,
            "backend_cors_origins": TEST_FRONTEND_ORIGIN,
            "allowed_google_sub": sub,
            "session_cookie_secure": False,
        }
    )

    db = get_session_factory()()
    try:
        user = User(google_sub=sub, email="sync@example.test", full_name="Sync Owner")
        db.add(user)
        db.flush()
        user_id = user.id
        db.add(
            UserSession(
                user_id=user.id,
                token_hash=sha256_hex(raw_sess),
                csrf_token_hash=sha256_hex(raw_csrf),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            )
        )
        db.commit()
    finally:
        db.close()

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app, base_url=TEST_FRONTEND_ORIGIN)
    client.cookies.set(SESSION_COOKIE_NAME, raw_sess)
    client.cookies.set(CSRF_COOKIE_NAME, raw_csrf)
    headers = {"Origin": TEST_FRONTEND_ORIGIN, "X-CSRF-Token": raw_csrf}

    yield client, headers, user_id, device_a, device_b, base.database_url

    mig_dsn = base.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(mig_dsn, autocommit=True) as conn:
        conn.execute("DELETE FROM public.users WHERE id = %s", (user_id,))


def _push(client: TestClient, headers: dict, device_id, ops: list[dict]):
    resp = client.post(
        "/api/sync/push",
        json={"device_id": str(device_id), "operations": ops},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["results"]


def _resolve(client: TestClient, headers: dict, conflict_id: str, body: dict):
    resp = client.post(
        f"/api/sync/conflicts/{conflict_id}/resolve",
        json=body,
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_push_duplicate_k1_and_incremental_pull(sync_client) -> None:
    client, headers, _, dev_a, _, _ = sync_client
    res_id = str(uuid4())
    k1_create = str(uuid4())

    op = {
        "idempotency_key": k1_create,
        "entity_type": "learning_resources",
        "entity_id": res_id,
        "operation_type": "create",
        "base_version": None,
        "payload": {
            "title": "Python Crash Course",
            "resource_type": "youtube",
            "status": "in_progress",
            "progress_percent": 35,
            "resume_point": "01:25:30",
        },
    }
    r1 = _push(client, headers, dev_a, [op])
    assert r1[0]["status"] == "applied"
    assert r1[0]["resulting_version"] == 1
    first_seq = r1[0]["sync_seq"]

    # Duplicate K1 replay must return EXACT cached result without error or double-write
    r2 = _push(client, headers, dev_a, [op])
    assert r2[0] == r1[0]

    # Pull from cursor 0 returns the created resource
    pull1 = client.get("/api/sync/pull?cursor=0&limit=50").json()
    assert any(c["record"]["id"] == res_id for c in pull1["changes"])
    assert pull1["next_cursor"] >= first_seq

    # Incremental pull from next_cursor returns empty
    pull2 = client.get(f"/api/sync/pull?cursor={pull1['next_cursor']}&limit=50").json()
    assert pull2["changes"] == []
    assert pull2["tombstones"] == []
    assert pull2["next_cursor"] == pull1["next_cursor"]


def test_partial_batch_failure_preserves_valid_ops(sync_client) -> None:
    client, headers, _, dev_a, _, _ = sync_client
    good_id, bad_id = str(uuid4()), str(uuid4())
    results = _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": good_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "Valid Course", "progress_percent": 20},
            },
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": bad_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "Invalid Progress", "progress_percent": 150},
            },
        ],
    )
    assert results[0]["status"] == "applied"
    assert results[1]["status"] == "rejected"

    pull = client.get("/api/sync/pull?cursor=0&limit=50").json()
    ids = {c["record"]["id"] for c in pull["changes"] if c["entity_type"] == "learning_resources"}
    assert good_id in ids
    assert bad_id not in ids


def test_soft_delete_restore_and_tombstone_propagation(sync_client) -> None:
    client, headers, _, dev_a, dev_b, db_url = sync_client
    res_id = str(uuid4())

    # Create
    _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "FastAPI Docs", "progress_percent": 10},
            }
        ],
    )
    # Soft delete -> creates deleted_items row
    r_del = _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "delete",
                "base_version": 1,
                "payload": {},
            }
        ],
    )
    assert r_del[0]["status"] == "applied"
    assert r_del[0]["record"]["deleted_at"] is not None

    pull_del = client.get("/api/sync/pull?cursor=0&limit=100").json()
    assert any(c["entity_type"] == "deleted_items" and c["record"]["entity_id"] == res_id for c in pull_del["changes"])
    cursor_after_del = pull_del["next_cursor"]

    # Restore -> clears deleted_at & deletes deleted_items (emitting tombstone for deleted_items!)
    r_res = _push(
        client,
        headers,
        dev_b,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "restore",
                "base_version": 2,
                "payload": {},
            }
        ],
    )
    assert r_res[0]["status"] == "applied"
    assert r_res[0]["record"]["deleted_at"] is None

    pull_restore = client.get(f"/api/sync/pull?cursor={cursor_after_del}&limit=100").json()
    assert any(t["entity_type"] == "deleted_items" for t in pull_restore["tombstones"])

    # Hard purge as mlh_app -> SECURITY DEFINER trigger emits tombstone for resource
    app_dsn = db_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(app_dsn, autocommit=True) as conn:
        conn.execute("DELETE FROM public.learning_resources WHERE id = %s", (res_id,))

    pull_purge = client.get(f"/api/sync/pull?cursor={pull_restore['next_cursor']}&limit=100").json()
    assert any(
        t["entity_type"] == "learning_resources" and t["entity_id"] == res_id
        for t in pull_purge["tombstones"]
    )


def test_conflicts_k2_replay_already_resolved_and_c1_to_c2_chaining(sync_client) -> None:
    client, headers, _, dev_a, dev_b, _ = sync_client
    res_id = str(uuid4())

    # Initial create (v1)
    _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "React Course", "progress_percent": 10, "notes": "init"},
            }
        ],
    )

    # Device A updates v1 -> v2
    r_a = _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 1,
                "payload": {"title": "React Course", "progress_percent": 50, "notes": "laptop"},
            }
        ],
    )
    assert r_a[0]["resulting_version"] == 2

    # Device B offline edits stale v1 -> creates conflict C1!
    k1_conflict = str(uuid4())
    r_b = _push(
        client,
        headers,
        dev_b,
        [
            {
                "idempotency_key": k1_conflict,
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 1,
                "payload": {"title": "React Course", "progress_percent": 40, "notes": "phone"},
            }
        ],
    )
    assert r_b[0]["status"] == "conflict"
    c1_id = r_b[0]["conflict_id"]
    assert r_b[0]["server_version"] == 2

    # Device A makes ANOTHER edit v2 -> v3 while user reviews C1
    _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 2,
                "payload": {"title": "React Course", "progress_percent": 65, "notes": "laptop-v3"},
            }
        ],
    )

    # Device B resolves C1 with stale base_version=2 -> C1 becomes superseded, C2 opened!
    k2_stale = str(uuid4())
    res_c1 = _resolve(
        client,
        headers,
        c1_id,
        {
            "idempotency_key": k2_stale,
            "base_version": 2,
            "resolution": "manual_merge",
            "merged_payload": {"title": "React Course", "progress_percent": 55, "notes": "merged"},
        },
    )
    assert res_c1["status"] == "conflict"
    assert res_c1["superseded_conflict_id"] == c1_id
    c2_id = res_c1["conflict_id"]
    assert res_c1["server_version"] == 3

    # Verify C1 is marked resolved + superseded
    all_conflicts = client.get("/api/sync/conflicts?status=all").json()
    c1_row = next(c for c in all_conflicts if c["id"] == c1_id)
    assert c1_row["status"] == "resolved"
    assert c1_row["resolution"] == "superseded"

    # Duplicate K2 retry returns exact cached superseded->C2 response
    res_k2_dup = _resolve(
        client,
        headers,
        c1_id,
        {
            "idempotency_key": k2_stale,
            "base_version": 2,
            "resolution": "manual_merge",
            "merged_payload": {"title": "React Course", "progress_percent": 55, "notes": "merged"},
        },
    )
    assert res_k2_dup == res_c1

    # Resolving C1 with a DIFFERENT key K3 returns already_resolved
    k3_other = str(uuid4())
    res_k3 = _resolve(
        client,
        headers,
        c1_id,
        {"idempotency_key": k3_other, "base_version": 2, "resolution": "keep_server"},
    )
    assert res_k3["status"] == "already_resolved"

    # Resolve C2 cleanly with fresh K4 and base_version=3 (manual_merge -> v4)
    k4 = str(uuid4())
    res_c2 = _resolve(
        client,
        headers,
        c2_id,
        {
            "idempotency_key": k4,
            "base_version": 3,
            "resolution": "manual_merge",
            "merged_payload": {"title": "React Course", "progress_percent": 70, "notes": "final merge"},
        },
    )
    assert res_c2["status"] == "resolved"
    assert res_c2["resulting_version"] == 4
    assert res_c2["record"]["notes"] == "final merge"

    # Duplicate K4 replay never bumps version to 5
    res_k4_dup = _resolve(
        client,
        headers,
        c2_id,
        {
            "idempotency_key": k4,
            "base_version": 3,
            "resolution": "manual_merge",
            "merged_payload": {"title": "React Course", "progress_percent": 70, "notes": "final merge"},
        },
    )
    assert res_k4_dup == res_c2

    open_conflicts = client.get("/api/sync/conflicts?status=open").json()
    assert open_conflicts == []


def test_keep_local_and_keep_server_resolutions(sync_client) -> None:
    client, headers, _, dev_a, dev_b, _ = sync_client
    res_id = str(uuid4())
    _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "SQL Mastery", "progress_percent": 10},
            }
        ],
    )
    _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 1,
                "payload": {"title": "SQL Mastery", "progress_percent": 30},
            }
        ],
    )
    conf = _push(
        client,
        headers,
        dev_b,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 1,
                "payload": {"title": "SQL Mastery", "progress_percent": 45},
            }
        ],
    )[0]
    r_local = _resolve(
        client,
        headers,
        conf["conflict_id"],
        {
            "idempotency_key": str(uuid4()),
            "base_version": 2,
            "resolution": "keep_local",
            "merged_payload": {"title": "SQL Mastery", "progress_percent": 45},
        },
    )
    assert r_local["status"] == "resolved"
    assert r_local["resulting_version"] == 3
    assert r_local["record"]["progress_percent"] == 45

    # Now trigger another conflict and choose keep_server
    conf2 = _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "update",
                "base_version": 2,
                "payload": {"title": "SQL Mastery", "progress_percent": 15},
            }
        ],
    )[0]
    r_srv = _resolve(
        client,
        headers,
        conf2["conflict_id"],
        {
            "idempotency_key": str(uuid4()),
            "base_version": 3,
            "resolution": "keep_server",
        },
    )
    assert r_srv["status"] == "resolved"
    assert r_srv["resulting_version"] == 3
    assert r_srv["record"]["progress_percent"] == 45


def test_http_pull_waits_for_concurrent_db_write(sync_client) -> None:
    client, headers, user_id, dev_a, _, db_url = sync_client
    res_id = str(uuid4())
    r_init = _push(
        client,
        headers,
        dev_a,
        [
            {
                "idempotency_key": str(uuid4()),
                "entity_type": "learning_resources",
                "entity_id": res_id,
                "operation_type": "create",
                "base_version": None,
                "payload": {"title": "Before Concurrent", "progress_percent": 0},
            }
        ],
    )
    cursor_before = r_init[0]["sync_seq"]
    app_dsn = db_url.replace("postgresql+psycopg://", "postgresql://", 1)
    writer_locked = threading.Event()
    pull_started = threading.Event()
    pull_result: dict = {}

    def db_writer() -> None:
        with psycopg.connect(app_dsn, autocommit=False) as wconn:
            wconn.execute(
                "UPDATE public.learning_resources SET title = 'After Concurrent' WHERE id = %s",
                (res_id,),
            )
            writer_locked.set()
            pull_started.wait(timeout=5)
            time.sleep(0.25)
            wconn.commit()

    def http_puller() -> None:
        writer_locked.wait(timeout=5)
        pull_started.set()
        pull_result["data"] = client.get(f"/api/sync/pull?cursor={cursor_before}&limit=50").json()

    t1 = threading.Thread(target=db_writer)
    t2 = threading.Thread(target=http_puller)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert any(
        c["record"]["id"] == res_id and c["record"]["title"] == "After Concurrent"
        for c in pull_result["data"]["changes"]
    )
