"""测试敏感文本脱敏。Tests for sensitive text redaction."""

from fastapi.testclient import TestClient

from app.main import create_app
from app.mock_model import MockModel
from app.providers import MailProviderError
from app.security import redact_sensitive


def test_sensitive_values_are_redacted():
    raw = "user@example.com password=hunter2 token=abc123"

    redacted = redact_sensitive(raw)

    assert "user@example.com" not in redacted
    assert "hunter2" not in redacted
    assert "abc123" not in redacted
    assert "***@***" in redacted



def test_provider_error_is_redacted_at_api_boundary(tmp_path):
    class LeakyProvider:
        account_id = "account-leaky"
        provider_name = "qq"

        def __init__(self, **_kwargs):
            pass

        def test_connection(self):
            raise MailProviderError(
                "user@qq.com token=super-secret",
                code="leaky_test_error",
            )

    app = create_app(tmp_path / "redaction.sqlite3", model=MockModel())
    with TestClient(app) as client:
        client.app.state.workflow_service._qq_provider_factory = LeakyProvider
        response = client.post(
            "/api/mail/account",
            json={
                "email_address": "user@qq.com",
                "authorization_code": "client-code-123",
            },
        )

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "user@qq.com" not in detail
    assert "super-secret" not in detail
    assert "***@***" in detail
    assert "token=***" in detail
