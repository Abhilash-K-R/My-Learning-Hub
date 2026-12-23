"""Phase 4 comprehensive live PostgreSQL 17 integration tests for all 15 API groups."""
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
def api_client():
    base = get_settings()
    if not base.database_url or not base.migration_database_url:
        pytest.skip("PostgreSQL env vars not configured")

    sub = f"core-api-sub-{uuid4()}"
    raw_sess = f"sess-{uuid4()}"
    raw_csrf = f"csrf-{uuid4()}"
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
        user = User(google_sub=sub, email="core@example.test", full_name="Core Tester")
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

    yield client, headers, user_id

    mig_dsn = base.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(mig_dsn, autocommit=True) as conn:
        conn.execute("DELETE FROM public.users WHERE id = %s", (user_id,))


def test_unauthenticated_core_routes_rejected() -> None:
    app = create_app()
    client = TestClient(app, base_url=TEST_FRONTEND_ORIGIN)
    for path in ("/api/dashboard", "/api/resources", "/api/accounts", "/api/tracks", "/api/search?q=py"):
        assert client.get(path).status_code == 401


def test_group_a_resources_accounts_conversations_dashboard(api_client) -> None:
    client, h, _ = api_client

    # Bad URL scheme rejected
    bad_res = client.post(
        "/api/resources",
        json={"title": "XSS", "url": "javascript:alert(1)"},
        headers=h,
    )
    assert bad_res.status_code == 422

    # Resource create -> progress -> complete -> reopen
    res = client.post(
        "/api/resources",
        json={"title": "Python Full Course", "url": "https://youtube.com/watch?v=123", "resource_type": "youtube"},
        headers=h,
    )
    assert res.status_code == 201
    res_id = res.json()["id"]

    prog = client.post(
        f"/api/resources/{res_id}/progress",
        json={"progress_percent": 100, "resume_point": "01:25:30", "study_minutes": 45},
        headers=h,
    )
    assert prog.status_code == 200
    assert prog.json()["status"] == "completed"
    assert prog.json()["resume_point"] == "01:25:30"

    reopened = client.post(f"/api/resources/{res_id}/reopen", headers=h)
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "in_progress"
    assert reopened.json()["completed_at"] is None

    # Accounts normalized duplicate check (409)
    a1 = client.post(
        "/api/accounts",
        json={"service_name": "ChatGPT", "registered_email": "me@example.test", "category": "ai", "purpose_label": "learning"},
        headers=h,
    )
    assert a1.status_code == 201
    acc_id = a1.json()["id"]

    dup = client.post(
        "/api/accounts",
        json={"service_name": "  chatgpt ", "registered_email": "ME@EXAMPLE.TEST", "category": "ai"},
        headers=h,
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_account"

    # AI Conversation linked to account; deleting account keeps conversation active!
    conv = client.post(
        "/api/conversations",
        json={"title": "Python File Handling", "platform": "chatgpt", "account_id": acc_id},
        headers=h,
    )
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    assert client.delete(f"/api/accounts/{acc_id}", headers=h).status_code == 200
    assert client.get(f"/api/conversations/{conv_id}").status_code == 200

    # Dashboard reflects live counts
    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert dash.json()["counts"]["total_resources"] == 1
    assert dash.json()["counts"]["resources_in_progress"] == 1
    assert dash.json()["weekly_summary"]["study_minutes"] >= 45


def test_group_b_tracks_topics_reparenting_tasks_projects_links(api_client) -> None:
    client, h, _ = api_client

    t1 = client.post("/api/tracks", json={"title": "Python Track"}, headers=h).json()
    t2 = client.post("/api/tracks", json={"title": "Java Track"}, headers=h).json()

    root = client.post("/api/roadmap-topics", json={"track_id": t1["id"], "title": "Basics"}, headers=h).json()
    mid = client.post(
        "/api/roadmap-topics",
        json={"track_id": t1["id"], "parent_topic_id": root["id"], "title": "Data Structures"},
        headers=h,
    ).json()
    leaf = client.post(
        "/api/roadmap-topics",
        json={"track_id": t1["id"], "parent_topic_id": mid["id"], "title": "Lists"},
        headers=h,
    ).json()

    # Cross-track parent rejected
    cross = client.post(
        "/api/roadmap-topics",
        json={"track_id": t2["id"], "parent_topic_id": root["id"], "title": "Illegal"},
        headers=h,
    )
    assert cross.status_code == 422

    # Cycle rejected (root -> leaf)
    cyc = client.patch(f"/api/roadmap-topics/{root['id']}", json={"parent_topic_id": leaf["id"]}, headers=h)
    assert cyc.status_code == 422

    # Delete mid topic -> permanently purge -> leaf promoted to root!
    assert client.delete(f"/api/roadmap-topics/{mid['id']}", headers=h).status_code == 200
    bin_items = client.get("/api/recycle-bin").json()
    mid_bin = next(i for i in bin_items if i["entity_id"] == mid["id"])
    assert client.delete(f"/api/recycle-bin/{mid_bin['id']}?confirm=true", headers=h).status_code == 200
    leaf_after = client.get(f"/api/roadmap-topics/{leaf['id']}").json()
    assert leaf_after["parent_topic_id"] is None or leaf_after["parent_topic_id"] == root["id"]
    assert leaf_after["parent_topic_id"] == root["id"]

    # Link independent resource & project & task to track
    res = client.post("/api/resources", json={"title": "FastAPI Docs"}, headers=h).json()
    proj = client.post("/api/projects", json={"title": "Hospital Queue", "technologies": ["FastAPI", "React"]}, headers=h).json()
    task = client.post("/api/tasks", json={"title": "Build auth", "priority": "high"}, headers=h).json()

    l1 = client.post("/api/links/track_resources", json={"track_id": t1["id"], "resource_id": res["id"]}, headers=h)
    assert l1.status_code == 201
    l2 = client.post("/api/links/task_links", json={"task_id": task["id"], "project_id": proj["id"]}, headers=h)
    assert l2.status_code == 201
    assert client.post(f"/api/tasks/{task['id']}/complete", headers=h).json()["status"] == "done"

    # Soft-delete track -> grouped topics hidden, resource STILL active!
    del_t = client.delete(f"/api/tracks/{t1['id']}", headers=h).json()
    assert del_t["grouped_topics_count"] == 2
    assert client.get(f"/api/resources/{res['id']}").status_code == 200

    # Restore track -> grouped topics come back with original IDs!
    bin_items = client.get("/api/recycle-bin").json()
    t_bin = next(i for i in bin_items if i["entity_id"] == t1["id"])
    rest = client.post(f"/api/recycle-bin/{t_bin['id']}/restore", headers=h).json()
    assert rest["restored_topics_count"] == 2
    assert client.get(f"/api/roadmap-topics/{leaf['id']}").status_code == 200


def test_group_c_focus_activity_and_universal_search_11_modules(api_client) -> None:
    client, h, _ = api_client
    kw = "quantumpython"

    client.post("/api/resources", json={"title": f"{kw} guide"}, headers=h)
    client.post("/api/conversations", json={"title": f"{kw} chat", "platform": "gemini"}, headers=h)
    client.post("/api/accounts", json={"service_name": f"{kw}-svc", "registered_email": "q@example.test", "category": "ai"}, headers=h)
    client.post("/api/projects", json={"title": f"{kw} app", "technologies": ["Python"]}, headers=h)
    tr = client.post("/api/tracks", json={"title": f"{kw} track"}, headers=h).json()
    client.post("/api/roadmap-topics", json={"track_id": tr["id"], "title": f"{kw} topic"}, headers=h)
    client.post("/api/tasks", json={"title": f"{kw} task"}, headers=h)
    client.post(
        "/api/reminders",
        json={"title": f"{kw} rem", "remind_at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()},
        headers=h,
    )
    client.post("/api/activity", json={"action_type": "manual_note", "summary": f"Studied {kw}"}, headers=h)
    rev = client.get("/api/weekly-reviews/current").json()
    client.patch(f"/api/weekly-reviews/{rev['id']}", json={"wins_notes": f"Learned {kw}"}, headers=h)

    fs = client.post("/api/focus-sessions", json={"objective": f"Focus {kw}"}, headers=h).json()
    assert client.post(f"/api/focus-sessions/{fs['id']}/pause", headers=h).json()["status"] == "paused"
    assert client.post(f"/api/focus-sessions/{fs['id']}/resume", headers=h).json()["status"] == "running"
    assert client.post(f"/api/focus-sessions/{fs['id']}/complete", json={"session_notes": "Done!"}, headers=h).json()["status"] == "completed"

    search = client.get(f"/api/search?q={kw}").json()
    assert len(search["groups"]) == 11
    assert search["total"] >= 11


def test_group_d_reminders_recurrence_and_weekly_review(api_client) -> None:
    client, h, _ = api_client
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    rem = client.post(
        "/api/reminders",
        json={"title": "Daily DSA", "remind_at": future.isoformat(), "repeat_rule": "daily_until_done"},
        headers=h,
    ).json()

    snoozed = client.post(f"/api/reminders/{rem['id']}/snooze", json={"snooze_minutes": 30}, headers=h).json()
    assert snoozed["status"] == "snoozed"

    completed = client.post(f"/api/reminders/{rem['id']}/complete", headers=h).json()
    assert completed["status"] == "scheduled"  # advances to next day!

    logs = client.get(f"/api/reminders/logs?reminder_id={rem['id']}").json()
    assert len(logs) == 2

    rev = client.get("/api/weekly-reviews/current").json()
    assert "metrics_snapshot" in rev
    assert "suggested_next_actions" in rev


def test_group_e_backup_validate_restore_csv_and_sync_compat(api_client) -> None:
    client, h, _ = api_client
    res = client.post("/api/resources", json={"title": "Backup Me", "progress_percent": 60}, headers=h).json()
    tr = client.post("/api/tracks", json={"title": "Backup Track"}, headers=h).json()
    client.post("/api/links/track_resources", json={"track_id": tr["id"], "resource_id": res["id"]}, headers=h)

    exported = client.get("/api/backup/export.json").json()
    assert exported["schema_version"] == "1.0"
    assert "user_sessions" not in exported["data"]
    assert "google_sub" not in exported.get("user_preferences", {})

    # Malformed backup rejected before touching DB
    bad_val = client.post("/api/backup/validate", json={"schema_version": "9.9", "data": {}}, headers=h)
    assert bad_val.status_code == 400

    # Valid backup validates cleanly
    ok_val = client.post("/api/backup/validate", json=exported, headers=h)
    assert ok_val.status_code == 200
    assert ok_val.json()["valid"] is True

    # Replace without confirm_replace fails
    assert (
        client.post("/api/backup/restore", json={"mode": "replace", "backup": exported}, headers=h).status_code == 400
    )

    # Atomic replace restore succeeds and stays visible via Phase 3 sync pull!
    restored = client.post(
        "/api/backup/restore",
        json={"mode": "replace", "confirm_replace": True, "backup": exported},
        headers=h,
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "restored"

    pull = client.get("/api/sync/pull?cursor=0&limit=100").json()
    assert any(c["entity_type"] == "learning_resources" and c["record"]["title"] == "Backup Me" for c in pull["changes"])

    # CSV export works
    csv_resp = client.get("/api/backup/export.csv?table=learning_resources")
    assert csv_resp.status_code == 200
    assert "Backup Me" in csv_resp.text
