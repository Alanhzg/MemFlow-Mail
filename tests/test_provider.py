"""测试模拟邮箱 Provider。Tests for the mock mail provider."""

from app.mock_model import MockModel
from app.providers import MockMailProvider


def test_mock_provider_returns_four_messages():
    provider = MockMailProvider()

    assert provider.test_connection()["ok"] is True
    assert len(provider.fetch_messages()["messages"]) == 4


def test_mock_provider_returns_copies():
    provider = MockMailProvider()
    first = provider.get_message("mock-001")
    first["subject"] = "被修改"

    assert provider.get_message("mock-001")["subject"] == "项目进度确认"


def test_mock_send_is_idempotent():
    provider = MockMailProvider()
    reply = {"to": "teacher@example.com", "subject": "Re", "body": "收到"}

    first = provider.send_reply(reply, idempotency_key="thread-1:send_email")
    second = provider.send_reply(reply, idempotency_key="thread-1:send_email")

    assert first == second
    assert first["message_id"] == "mock-sent-001"


def test_english_financial_email_is_escalated():
    result = MockModel().classify(
        {
            "subject": "Invoice and bank account change",
            "body": "Please transfer funds to this new account number.",
        }
    )

    assert result.classification == "ESCALATE"
    assert result.risk_level == "high"


def test_chinese_verification_code_is_notify_without_reply():
    result = MockModel().classify(
        {
            "subject": "您的 EA 安全代码：796534",
            "body": "这是您的登录验证码，请勿与他人分享，并检查账号安全设置。",
        }
    )

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"


def test_english_one_time_password_is_notify_before_password_risk_rule():
    result = MockModel().classify(
        {
            "subject": "Your one-time password is 482913",
            "body": "Use this OTP to verify your account. Do not reply.",
        }
    )

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"


def test_mock_draft_has_no_internal_preference_annotation():
    result = MockModel().draft(
        {"from_name": "王老师", "subject": "进度", "body": "请回复"},
        [{"content": "保持正式"}],
    )

    assert "已应用偏好" not in result.body
