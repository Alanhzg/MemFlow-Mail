"""测试 FastAPI 接口。Tests for the FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.main import create_app


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "api.sqlite3"))


def test_health_and_mock_messages(tmp_path):
    with _client(tmp_path) as client:
        health = client.get("/api/health")
        messages = client.get("/api/messages")

    assert health.status_code == 200
    assert health.json() == {"status": "ok", "stage": "1", "provider": "mock"}
    assert messages.status_code == 200
    assert len(messages.json()) == 4


def test_start_draft_run_creates_pending_approval(tmp_path):
    with _client(tmp_path) as client:
        response = client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "api-draft"},
        )
        approvals = client.get("/api/approvals")

    assert response.status_code == 201
    assert response.json()["status"] == "pending_approval"
    assert response.json()["classification"] == "DRAFT"
    assert approvals.json()[0]["thread_id"] == "api-draft"


def test_approve_edited_draft_and_create_candidate_memory(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "api-approve"},
        )
        decision = client.post(
            "/api/approvals/api-approve/decision",
            json={
                "decision": "approve",
                "edited_draft": "王老师您好，周五前提交演示版本。",
            },
        )
        memories = client.get("/api/memories")

    assert decision.status_code == 200
    assert decision.json()["state"]["execution_result"]["executed"] is True
    assert any(item["status"] == "candidate" for item in memories.json())


def test_reject_does_not_execute_send(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "api-reject"},
        )
        response = client.post(
            "/api/approvals/api-reject/decision",
            json={"decision": "reject", "feedback": "暂不回复"},
        )

    assert response.status_code == 200
    assert response.json()["state"]["execution_result"]["executed"] is False


def test_unknown_message_returns_404(tmp_path):
    with _client(tmp_path) as client:
        response = client.post("/api/runs", json={"email_id": "missing"})

    assert response.status_code == 404

