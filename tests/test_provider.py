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


def test_bulk_message_is_notify_even_when_it_requests_a_reply():
    result = MockModel().classify(
        {
            "from": "events@example.com",
            "subject": "参会确认",
            "body": "请回复是否参会。",
            "precedence": "bulk",
        }
    )

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"
    assert "群发" in result.reason


def test_explicit_no_reply_is_notify_before_high_risk_rule():
    result = MockModel().classify(
        {
            "from": "finance@example.com",
            "subject": "付款状态通知",
            "body": "本月付款已经完成，此邮件无需回复。",
        }
    )

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"
    assert "无需回复" in result.reason


def test_social_platform_system_push_is_notify_without_reply():
    result = MockModel().classify(
        {
            "from": "follow-suggestions@mail.instagram.com",
            "from_name": "Instagram",
            "subject": "在动态中查看更多账户",
            "body": (
                "根据你的兴趣推荐的账户。你可能有 1 条通知未读。"
                "此邮件发给 user@example.com，如果不希望再收到这类邮件，请退订。"
            ),
        }
    )

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"


def test_human_recommendation_email_is_still_draft():
    result = MockModel().classify(
        {
            "from": "friend@example.com",
            "subject": "给你推荐一本书",
            "body": "这本书很适合你，读完后告诉我感受。",
        }
    )

    assert result.classification == "DRAFT"


def test_mock_draft_has_no_internal_preference_annotation():
    result = MockModel().draft(
        {"from_name": "王老师", "subject": "进度", "body": "请回复"},
        [{"content": "保持正式"}],
    )

    assert "已应用偏好" not in result.body
