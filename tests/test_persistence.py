"""测试 SQLite 业务持久化。Tests for SQLite business persistence."""

import sqlite3

import pytest

from app.persistence import SQLiteRepository


def test_memory_survives_repository_recreation(tmp_path):
    db_path = tmp_path / "memflow.sqlite3"
    first = SQLiteRepository(db_path)
    first.upsert_memory(
        memory_id="mem-test",
        user_id="user-demo",
        account_id="account-mock",
        memory_type="semantic",
        content="偏好简短回复",
        source_type="test",
        source_id="test-source",
        confidence=0.5,
        status="candidate",
    )

    second = SQLiteRepository(db_path)
    memories = second.list_memories(account_id="account-mock")

    assert len(memories) == 1
    assert memories[0]["content"] == "偏好简短回复"


def test_unused_fts_index_is_removed_without_losing_memories(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    repository = SQLiteRepository(db_path)
    repository.upsert_memory(
        memory_id="legacy-memory",
        user_id="user-demo",
        account_id="account-mock",
        memory_type="semantic",
        content="偏好简短回复",
        source_type="test",
        source_id="legacy-source",
        confidence=0.5,
        status="active",
    )
    with sqlite3.connect(db_path) as connection:
        connection.execute("CREATE VIRTUAL TABLE memories_fts USING fts5(memory_id UNINDEXED, content)")
        connection.execute("INSERT INTO memories_fts VALUES (?, ?)", ("legacy-memory", "偏好简短回复"))

    reopened = SQLiteRepository(db_path)
    assert reopened.get_memory("legacy-memory")["content"] == "偏好简短回复"
    with sqlite3.connect(db_path) as connection:
        index = connection.execute(
            "SELECT name FROM sqlite_master WHERE name='memories_fts'"
        ).fetchone()
    assert index is None


def test_approval_status_transition_is_persisted(tmp_path):
    repository = SQLiteRepository(tmp_path / "memflow.sqlite3")
    repository.save_pending_approval("thread-1", {"action": "send_email"})

    repository.complete_approval("thread-1", {"decision": "approve"})

    task = repository.get_approval("thread-1")
    assert task["status"] == "approved"
    assert task["decision"] == {"decision": "approve"}


def test_approval_cannot_be_completed_twice(tmp_path):
    repository = SQLiteRepository(tmp_path / "memflow.sqlite3")
    repository.save_pending_approval("thread-1", {"action": "send_email"})
    repository.complete_approval("thread-1", {"decision": "reject"})

    with pytest.raises(ValueError, match="已经处理"):
        repository.complete_approval("thread-1", {"decision": "approve"})
