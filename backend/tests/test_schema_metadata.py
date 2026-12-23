"""Static metadata verification tests (NOT a substitute for live PostgreSQL tests)."""
from app.models import Base

EXPECTED_TABLES = {
    # Identity & Device (3)
    "users",
    "user_sessions",
    "push_subscriptions",
    # Mutable Domain Entities (10)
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
    # Append-Only Streams (2)
    "notification_logs",
    "activity_logs",
    # Hybrid Join Tables (7)
    "track_resources",
    "track_conversations",
    "track_projects",
    "project_resources",
    "project_conversations",
    "resource_accounts",
    "task_links",
    # Recovery & Sync (4)
    "deleted_items",
    "sync_operations",
    "sync_conflicts",
    "sync_tombstones",
}


def test_all_26_tables_registered() -> None:
    actual = set(Base.metadata.tables.keys())
    assert len(actual) == 26
    assert actual == EXPECTED_TABLES


def test_sync_seq_has_no_server_default() -> None:
    for table_name, table in Base.metadata.tables.items():
        if "sync_seq" in table.c:
            col = table.c["sync_seq"]
            assert col.nullable is False, f"{table_name}.sync_seq must be NOT NULL"
            assert col.server_default is None, (
                f"{table_name}.sync_seq must NOT have a server_default"
            )


def test_roadmap_topics_same_track_parent_fk() -> None:
    topics = Base.metadata.tables["roadmap_topics"]
    fk_defs = {
        fk.name: (
            [el.parent.name for el in fk.elements],
            [el.target_fullname for el in fk.elements],
        )
        for fk in topics.foreign_key_constraints
    }
    assert "fk_roadmap_topics_same_track_parent" in fk_defs
    local_cols, targets = fk_defs["fk_roadmap_topics_same_track_parent"]
    assert local_cols == ["user_id", "track_id", "parent_topic_id"]
    assert targets == [
        "roadmap_topics.user_id",
        "roadmap_topics.track_id",
        "roadmap_topics.id",
    ]


def test_join_tables_use_single_uuid_pk() -> None:
    join_tables = (
        "track_resources",
        "track_conversations",
        "track_projects",
        "project_resources",
        "project_conversations",
        "resource_accounts",
        "task_links",
    )
    for name in join_tables:
        pk_cols = [c.name for c in Base.metadata.tables[name].primary_key.columns]
        assert pk_cols == ["id"], f"{name} must use single UUID PK 'id', got {pk_cols}"


def test_accounts_table_has_no_secret_columns() -> None:
    accounts = Base.metadata.tables["accounts"]
    forbidden = {"password", "password_hash", "otp", "recovery_code", "cookie", "api_key", "secret"}
    assert forbidden.isdisjoint(set(accounts.c.keys()))


def test_deleted_items_has_no_version_column() -> None:
    deleted_items = Base.metadata.tables["deleted_items"]
    assert "version" not in deleted_items.c
