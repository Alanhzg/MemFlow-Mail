"""测试邮件分类和路由。Tests for email classification and routing."""

import pytest

from app.mock_data import MOCK_EMAILS
from app.mock_model import MockModel
from app.routing import route_after_memory_rules, route_after_triage


@pytest.mark.parametrize(
    ("name", "classification", "risk_level", "route"),
    [
        ("ignore", "IGNORE", "low", "assess_priority"),
        ("notify", "NOTIFY", "low", "assess_priority"),
        ("draft", "DRAFT", "medium", "retrieve_memory"),
        ("escalate", "ESCALATE", "high", "retrieve_memory"),
    ],
)
def test_mock_classification_and_route(name, classification, risk_level, route):
    result = MockModel().classify(MOCK_EMAILS[name])

    assert result.classification == classification
    assert result.risk_level == risk_level
    assert route_after_triage({"classification": classification}) == route


@pytest.mark.parametrize(
    "email",
    [
        {
            "subject": "付款请求",
            "body": "请将款项转到新账号。",
            "precedence": "bulk",
        },
        {
            "subject": "账号变更",
            "body": "请更新收款账号。",
            "list_unsubscribe": "<mailto:leave@example.com>",
        },
        {
            "subject": "转账确认",
            "body": "请勿回复此邮件。请尽快转账。",
        },
    ],
)
def test_bulk_or_no_reply_signals_cannot_downgrade_high_risk(email):
    result = MockModel().classify(email)

    assert result.classification == "ESCALATE"
    assert result.risk_level == "high"
    assert route_after_triage({"classification": result.classification}) == "retrieve_memory"


@pytest.mark.parametrize(
    "email",
    [
        {
            "subject": "社区动态",
            "body": "欢迎关注我们的社交账号，查看最新活动。",
            "list_id": "news.example.com",
        },
        {
            "subject": "服务功能更新",
            "body": "账单模板支持 billing e.g. invoices 等示例。",
            "list_unsubscribe": "<mailto:leave@example.com>",
        },
        {
            "subject": "邮箱安全提醒",
            "body": "保护账号安全，警惕转账诈骗。请勿向陌生人转账。",
            "auto_submitted": "auto-generated",
        },
        {
            "subject": "会员服务提醒",
            "body": "绑定音乐账号即可使用会员权益。",
            "precedence": "bulk",
        },
        {
            "subject": "防诈骗安全提醒",
            "body": "勿转账；任何要求转账汇款的邮件都是诈骗。",
            "auto_submitted": "auto-generated",
        },
        {
            "subject": "两步验证",
            "body": "请使用以下代码验证你的账户，完成登录。",
            "auto_submitted": "auto-generated",
        },
        {
            "subject": "账户密码已更改",
            "body": "本次更改已完成，此邮件无需回复。",
        },
    ],
)
def test_informational_risk_words_do_not_create_high_risk_approval(email):
    result = MockModel().classify(email)

    assert result.classification == "NOTIFY"
    assert result.risk_level == "low"


def test_unknown_classification_is_rejected():
    with pytest.raises(ValueError, match="Unsupported classification"):
        route_after_triage({"classification": "UNKNOWN"})


@pytest.mark.parametrize(
    ("classification", "route"),
    [
        ("DRAFT", "suggest_calendar"),
        ("ESCALATE", "review_action"),
        ("IGNORE", "update_memory"),
        ("NOTIFY", "update_memory"),
    ],
)
def test_route_after_memory_rules(classification, route):
    assert route_after_memory_rules({"classification": classification}) == route
