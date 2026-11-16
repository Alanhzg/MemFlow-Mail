"""测试 FastAPI 接口。Tests for the FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.deepseek_model import DeepSeekModel
from app.main import create_app
from app.mock_model import MockModel
from app.providers import MockMailProvider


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
        "timezone": "Asia/Shanghai",
    }
    assert messages.status_code == 200
    assert messages.json()["total"] == 4
    assert len(messages.json()["items"]) == 4
    assert messages.json()["has_more"] is False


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
    assert [task["title"] for task in response.json()["state"]["detected_tasks"]] == [
        "回复本周项目进度",
        "确认周五前能否提交演示版本",
    ]
    assert approvals.json()[0]["request"]["detected_tasks"][1]["due_text"] == "周五前"
    assert response.json()["state"]["priority"] in {"normal", "high", "urgent"}
    assert approvals.json()[0]["request"]["priority"] == response.json()["state"]["priority"]
    assert approvals.json()[0]["request"]["priority_reasons"]
    plan = response.json()["state"]["plan"]
    assert [step["tool"] for step in plan["steps"]] == [
        "memory.search",
        "policy.check",
        "calendar.detect",
        "model.draft",
        "approval.request",
        "mail.send",
    ]
    assert plan["steps"][-1]["requires_approval"] is True
    assert approvals.json()[0]["request"]["plan"] == plan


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
    assert any(item["status"] == "candidate" for item in memories.json()["items"])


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
    assert sync.json()["detail"] == "尚未绑定邮箱"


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


def test_duplicate_start_is_idempotent_per_thread_and_email(tmp_path):
    with _client(tmp_path) as client:
        first = client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "same-thread"},
        )
        same_thread = client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "same-thread"},
        )
        same_email = client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "other-thread"},
        )
        approvals = client.get("/api/approvals").json()
        runs = client.get("/api/runs").json()["items"]

    assert first.status_code == 201
    assert same_thread.status_code == same_email.status_code == 200
    assert first.json()["reused"] is False
    assert same_thread.json()["reused"] is True
    assert same_email.json()["reused"] is True
    assert same_thread.json()["thread_id"] == first.json()["thread_id"]
    assert same_email.json()["thread_id"] == first.json()["thread_id"]
    assert len(approvals) == 1
    assert len(runs) == 1


def test_completed_email_requires_explicit_reprocess(tmp_path):
    with _client(tmp_path) as client:
        first_response = client.post(
            "/api/runs",
            json={"email_id": "mock-002", "thread_id": "completed-first"},
        )
        reused_response = client.post(
            "/api/runs",
            json={"email_id": "mock-002", "thread_id": "ignored-new-id"},
        )
        reprocessed_response = client.post(
            "/api/runs",
            json={"email_id": "mock-002", "reprocess": True},
        )

    first = first_response.json()
    reused = reused_response.json()
    reprocessed = reprocessed_response.json()
    assert (first_response.status_code, reused_response.status_code, reprocessed_response.status_code) == (201, 200, 201)
    assert (first["reused"], reused["reused"], reprocessed["reused"]) == (False, True, False)
    assert reused["thread_id"] == first["thread_id"]
    assert reprocessed["thread_id"] != first["thread_id"]


def test_explicit_reprocess_is_blocked_while_approval_is_pending(tmp_path):
    with _client(tmp_path) as client:
        first = client.post("/api/runs", json={"email_id": "mock-001"})
        blocked = client.post("/api/runs", json={"email_id": "mock-001", "reprocess": True})
        runs = client.get("/api/runs").json()["items"]

    assert first.status_code == 201
    assert blocked.status_code == 409
    assert "待审批" in blocked.json()["detail"]
    assert len(runs) == 1


def test_thread_id_cannot_be_reused_for_another_email(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "claimed-thread"},
        )
        response = client.post(
            "/api/runs",
            json={"email_id": "mock-002", "thread_id": "claimed-thread"},
        )

    assert response.status_code == 409
    assert "另一封邮件" in response.json()["detail"]


def test_approval_includes_original_email_context(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "original-context"},
        )
        task = client.get("/api/approvals").json()[0]

    assert task["request"]["original_email"] == {
        "from": "teacher@example.com",
        "from_name": "王老师",
        "subject": "项目进度确认",
        "body": "请回复本周项目进度，并确认周五前能否提交演示版本。",
    }


def test_node_input_value_error_returns_422(tmp_path):
    class InvalidMailProvider(MockMailProvider):
        def get_message(self, external_id: str) -> dict:
            return {
                "message_id": external_id,
                "account_id": self.account_id,
                "from": "broken@example.com",
                "subject": "缺少正文",
            }

    with _client(tmp_path) as client:
        service = client.app.state.workflow_service
        service.provider = InvalidMailProvider()
        service._rebuild_graph()
        response = client.post(
            "/api/runs",
            json={"email_id": "broken-message", "thread_id": "invalid-input"},
        )

    assert response.status_code == 422
    assert "missing required fields" in response.json()["detail"]


def test_approval_cannot_be_decided_twice_via_api(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/api/runs",
            json={"email_id": "mock-001", "thread_id": "single-decision"},
        )
        first = client.post(
            "/api/approvals/single-decision/decision",
            json={"decision": "reject"},
        )
        repeated = client.post(
            "/api/approvals/single-decision/decision",
            json={"decision": "reject"},
        )

    assert first.status_code == 200
    assert repeated.status_code == 409

def test_messages_support_search_and_pagination(tmp_path):
    with _client(tmp_path) as client:
        first_page = client.get("/api/messages", params={"limit": 2})
        second_page = client.get(
            "/api/messages", params={"offset": 2, "limit": 2}
        )
        by_subject = client.get(
            "/api/messages", params={"query": "项目进度", "limit": 10}
        )
        by_sender = client.get(
            "/api/messages", params={"query": "teacher@example.com", "limit": 10}
        )

    assert first_page.status_code == 200
    assert len(first_page.json()["items"]) == 2
    assert first_page.json()["total"] == 4
    assert first_page.json()["has_more"] is True
    assert len(second_page.json()["items"]) == 2
    assert second_page.json()["has_more"] is False
    assert [item["message_id"] for item in by_subject.json()["items"]] == ["mock-001"]
    assert [item["message_id"] for item in by_sender.json()["items"]] == ["mock-001"]


def test_cors_allows_every_method_the_api_actually_uses(tmp_path):
    """PATCH/DELETE 也在使用，预检必须放行，否则跨域直接失败。"""

    with TestClient(create_app(tmp_path / "cors.sqlite3")) as client:
        allowed = client.options(
            "/api/memories/mem-001",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        deleted = client.options(
            "/api/mail/account",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "DELETE",
            },
        )

    assert allowed.status_code == 200
    assert "PATCH" in allowed.headers["access-control-allow-methods"]
    assert deleted.status_code == 200
    assert "DELETE" in deleted.headers["access-control-allow-methods"]


def test_health_reports_configured_timezone(tmp_path):
    """时区集中到配置后，健康检查应能反映当前生效的时区。"""

    with TestClient(create_app(tmp_path / "tz.sqlite3")) as client:
        payload = client.get("/api/health").json()

    assert payload["timezone"] == "Asia/Shanghai"
