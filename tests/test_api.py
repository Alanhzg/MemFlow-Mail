"""测试 FastAPI 接口。Tests for the FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.deepseek_model import DeepSeekModel
from app.main import create_app
from app.mock_model import MockModel


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "api.sqlite3", model=MockModel()))


def test_health_and_mock_messages(tmp_path):
    with _client(tmp_path) as client:
        health = client.get("/api/health")
        messages = client.get("/api/messages")

    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "stage": "4",
        "provider": "mock",
        "model": "mock",
    }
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


def test_unbound_qq_account_status_and_sync_error(tmp_path):
    with _client(tmp_path) as client:
        account = client.get("/api/mail/account")
        sync = client.post("/api/mail/sync")

    assert account.status_code == 200
    assert account.json()["connected"] is False
    assert sync.status_code == 409
    assert sync.json()["detail"] == "尚未绑定 QQ 邮箱"


def test_rejects_non_qq_account_before_connection(tmp_path):
    with _client(tmp_path) as client:
        response = client.post(
            "/api/mail/account",
            json={
                "email_address": "person@example.com",
                "authorization_code": "not-a-real-secret",
            },
        )

    assert response.status_code == 422


def test_empty_deepseek_draft_falls_back_and_still_reaches_approval(tmp_path):
    class EmptyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"choices": [{"message": {"content": ""}}]}

    model = DeepSeekModel(
        api_key="test-key",
        post=lambda *args, **kwargs: EmptyResponse(),
    )
    with TestClient(create_app(tmp_path / "fallback.sqlite3", model=model)) as client:
        response = client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "empty-deepseek"},
        )
        approvals = client.get("/api/approvals").json()

    assert response.status_code == 201
    assert response.json()["status"] == "pending_approval"
    assert response.json()["state"]["draft"]
    assert response.json()["state"]["draft_metadata"]["provider"] == "mock"
    assert "本地安全模板" in approvals[0]["request"]["draft_warning"]
