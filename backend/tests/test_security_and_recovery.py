"""Phase 6A security audit & disaster recovery verification tests against live PG17."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.dependencies import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from app.auth.security import generate_opaque_token, sha256_hex
from app.config import get_settings
from app.database.session import get_session_factory
from app.main import app
from app.models.identity import User, UserSession

ORIGIN = "http://localhost:5173"


def _create_authed_client() -> tuple[TestClient, dict[str, str], User]:
    settings = get_settings()
    db = get_session_factory()()
    sub = settings.allowed_google_sub or "test-owner-sub"
    user = db.execute(select(User).where(User.google_sub == sub)).scalar_one_or_none()
    if user is None:
        user = User(
            id=uuid4(),
            google_sub=sub,
            email="phase6a@local.test",
            full_name="Phase 6A Owner",
            timezone="Asia/Kolkata",
        )
        db.add(user)
        db.flush()

    raw_session = generate_opaque_token(24)
    raw_csrf = generate_opaque_token(24)
    sess = UserSession(
        user_id=user.id,
        token_hash=sha256_hex(raw_session),
        csrf_token_hash=sha256_hex(raw_csrf),
        device_label="Phase6A Security Test",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db.add(sess)
    db.commit()
    db.close()

    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, raw_session)
    client.cookies.set(CSRF_COOKIE_NAME, raw_csrf)
    headers = {"X-CSRF-Token": raw_csrf, "Origin": ORIGIN}
    return client, headers, user


def test_security_headers_and_no_store_on_api():
    client, _headers, _user = _create_authed_client()
    r_auth = client.get("/api/auth/me")
    assert r_auth.status_code == 200
    assert r_auth.headers.get("x-content-type-options") == "nosniff"
    assert r_auth.headers.get("x-frame-options") == "DENY"
    assert r_auth.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (r_auth.headers.get("permissions-policy") or "")
    assert r_auth.headers.get("cache-control") == "no-store"
    assert "default-src 'none'" in (r_auth.headers.get("content-security-policy") or "")

    r_dash = client.get("/api/dashboard")
    assert r_dash.status_code == 200
    assert r_dash.headers.get("cache-control") == "no-store"


def test_csv_export_neutralizes_formula_injection():
    client, headers, _user = _create_authed_client()
    rid = None
    try:
        r_create = client.post(
            "/api/resources",
            headers=headers,
            json={"title": "=CMD|' /C calc'!A0", "resource_type": "article"},
        )
        assert r_create.status_code == 201
        rid = r_create.json()["id"]

        r_csv = client.get("/api/backup/export.csv?table=learning_resources")
        assert r_csv.status_code == 200
        assert "'=CMD|' /C calc'!A0" in r_csv.text
    finally:
        if rid:
            client.delete(f"/api/resources/{rid}", headers=headers)


def test_backup_disaster_recovery_merge_invalid_and_rollback():
    client, headers, _user = _create_authed_client()
    track_id = res_id = conv_id = acc_id = topic_id = None
    try:
        # 1. Create representative records across modules
        acc = client.post(
            "/api/accounts",
            headers=headers,
            json={
                "service_name": "P6A-ChatGPT",
                "registered_email": f"p6a-{uuid4().hex[:6]}@test.local",
                "category": "ai",
            },
        )
        assert acc.status_code == 201
        acc_id = acc.json()["id"]

        track = client.post(
            "/api/tracks",
            headers=headers,
            json={"title": "P6A Recovery Track", "status": "active"},
        )
        assert track.status_code == 201
        track_id = track.json()["id"]

        topic = client.post(
            "/api/roadmap-topics",
            headers=headers,
            json={"track_id": track_id, "title": "P6A Nested Topic"},
        )
        assert topic.status_code == 201
        topic_id = topic.json()["id"]

        res = client.post(
            "/api/resources",
            headers=headers,
            json={
                "title": "P6A Recovery Resource",
                "resource_type": "youtube",
                "status": "in_progress",
                "progress_percent": 55,
                "resume_point": "00:45:10",
            },
        )
        assert res.status_code == 201
        res_id = res.json()["id"]

        conv = client.post(
            "/api/conversations",
            headers=headers,
            json={
                "title": "P6A Recovery Chat",
                "platform": "chatgpt",
                "account_id": acc_id,
            },
        )
        assert conv.status_code == 201
        conv_id = conv.json()["id"]

        # 2. Export JSON & validate
        r_exp = client.get("/api/backup/export.json")
        assert r_exp.status_code == 200
        backup = r_exp.json()
        assert backup["schema_version"] == "1.0"
        assert "users" not in backup["data"]
        assert "user_sessions" not in backup["data"]

        r_val = client.post("/api/backup/validate", headers=headers, json=backup)
        assert r_val.status_code == 200
        assert r_val.json()["valid"] is True

        # 3. Merge restore is idempotent (no duplicates created)
        r_merge = client.post(
            "/api/backup/restore",
            headers=headers,
            json={"mode": "merge", "confirm_replace": False, "backup": backup},
        )
        assert r_merge.status_code == 200
        all_tracks = client.get("/api/tracks").json()
        assert sum(1 for t in all_tracks if t["id"] == track_id) == 1

        # 4. Invalid backup rejected without touching data
        bad_backup = {**backup, "schema_version": "99.0"}
        r_bad = client.post("/api/backup/validate", headers=headers, json=bad_backup)
        assert r_bad.status_code == 400
        assert r_bad.json()["error"]["code"] == "invalid_backup"

        # 5. Broken internal FK (topic referencing missing track) rejected cleanly
        broken_fk = {
            "schema_version": "1.0",
            "data": {
                "learning_tracks": [],
                "roadmap_topics": [
                    {
                        "id": str(uuid4()),
                        "track_id": str(uuid4()),
                        "title": "Orphan Topic",
                    }
                ],
            },
        }
        r_fk = client.post(
            "/api/backup/restore",
            headers=headers,
            json={"mode": "merge", "confirm_replace": False, "backup": broken_fk},
        )
        assert r_fk.status_code == 400
        assert r_fk.json()["error"]["code"] == "invalid_backup"
        # Existing track still intact
        assert any(t["id"] == track_id for t in client.get("/api/tracks").json())
    finally:
        # Soft-delete test records cleanly
        for path in (
            f"/api/conversations/{conv_id}" if conv_id else None,
            f"/api/resources/{res_id}" if res_id else None,
            f"/api/roadmap-topics/{topic_id}" if topic_id else None,
            f"/api/tracks/{track_id}" if track_id else None,
            f"/api/accounts/{acc_id}" if acc_id else None,
        ):
            if path:
                client.delete(path, headers=headers)
