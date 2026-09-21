"""阶段3分层记忆验收测试。Acceptance tests for stage 3 hierarchical memory."""

from fastapi.testclient import TestClient

from app.main import create_app
from app.mock_model import MockModel
from app.persistence import SQLiteRepository
from app.service import MailWorkflowService


def _approval_state(thread_id: str, feedback: str) -> dict:
    """构造不依赖外部 API 的确定性审批结果。"""

    return {
        "user_id": "user-demo",
        "account_id": "account-mock",
        "thread_id": thread_id,
        "email": {
            "message_id": f"mail-{thread_id}",
            "from": "teacher@example.com",
            "from_name": "王老师",
            "subject": "项目进度",
        },
        "classification": "DRAFT",
        "risk_level": "medium",
        "draft": "王老师您好，项目正在推进。",
        "approval": {"decision": "approve", "feedback": feedback},
    }


def test_four_memory_types_are_structurally_distinct(tmp_path):
    with MailWorkflowService(tmp_path / "memory.sqlite3") as service:
        service.start("mock-001", thread_id="four-types")
        pending = service.repository.list_memories(account_id="account-mock")
        assert any(item["memory_type"] == "session" for item in pending)

        service.resume(
            "four-types",
            {"decision": "approve", "feedback": "回复老师时先说明完成日期"},
        )
        memories = service.repository.list_memories(account_id="account-mock")

    assert {"session", "semantic", "episodic", "procedural"} <= {
        item["memory_type"] for item in memories
    }
    assert all(isinstance(item["structured_value"], dict) for item in memories)


def test_retrieves_historical_case_for_same_contact(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    repository.upsert_memory(
        memory_id="history-teacher",
        user_id="user-demo",
        account_id="account-mock",
        memory_type="episodic",
        content="曾回复王老师项目延期，并给出新的交付日期。",
        structured_value={"contact": "teacher@example.com", "subject": "项目延期"},
        source_type="approval",
        source_id="approval:old-thread:episode",
        confidence=1.0,
        importance=0.7,
        status="active",
    )

    results = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="请确认项目交付日期",
    )

    found = next(item for item in results if item["memory_id"] == "history-teacher")
    assert found["structured_value"]["contact"] == "teacher@example.com"
    assert found["score"] > 1.0


def test_repeated_feedback_increases_confidence_and_evidence(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    repository.create_candidate_memory(_approval_state("feedback-1", "回复老师时先说明完成日期"))
    first = repository.list_memories(
        account_id="account-mock", memory_type="semantic", status="candidate"
    )[0]

    repository.create_candidate_memory(_approval_state("feedback-2", "回复老师时先说明完成日期"))
    second = repository.get_memory(first["memory_id"])

    assert first["confidence"] == 0.4
    assert second["confidence"] > first["confidence"]
    assert second["evidence_count"] == 2
    assert second["version"] == 2


def test_memory_can_be_edited_disabled_and_deleted(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    created = repository.create_explicit_memory(
        user_id="user-demo",
        account_id="account-mock",
        memory_type="semantic",
        content="回复保持简洁",
    )
    edited = repository.update_memory(
        created["memory_id"], content="回复保持简洁并给出日期", status="inactive"
    )
    repository.delete_memory(created["memory_id"])

    assert edited["version"] == 2
    assert edited["status"] == "inactive"
    assert repository.list_memories(account_id="account-mock") == []
    assert repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact=None,
        query_text="日期",
    ) == []


def test_approval_exposes_used_memory_and_source(tmp_path):
    with MailWorkflowService(tmp_path / "memory.sqlite3") as service:
        service.start("mock-001", thread_id="memory-evidence")
        task = service.repository.get_approval("memory-evidence")

    evidence = task["request"]["memory_evidence"]
    assert evidence
    assert {"memory_id", "memory_type", "content", "source_type", "source_id"} <= evidence[0].keys()


def test_memory_crud_api(tmp_path):
    app = create_app(tmp_path / "api.sqlite3", model=MockModel())
    with TestClient(app) as client:
        created = client.post(
            "/api/memories",
            json={
                "memory_type": "semantic",
                "content": "给老师的回复使用正式语气",
                "scope": "account",
            },
        )
        assert created.status_code == 201
        memory_id = created.json()["memory_id"]

        updated = client.patch(
            f"/api/memories/{memory_id}",
            json={"content": "给老师的回复简短且正式", "status": "inactive"},
        )
        assert updated.status_code == 200
        assert updated.json()["version"] == 2
        assert updated.json()["status"] == "inactive"

        deleted = client.delete(f"/api/memories/{memory_id}")
        assert deleted.status_code == 204
        visible_ids = {item["memory_id"] for item in client.get("/api/memories").json()}
        assert memory_id not in visible_ids
