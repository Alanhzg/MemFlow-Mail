"""测试邮件分类和路由。Tests for email classification and routing."""

import pytest

from app.mock_data import MOCK_EMAILS
from app.mock_model import MockModel
from app.routing import route_after_memory_rules, route_after_triage


@pytest.mark.parametrize(("subject", "body", "expected"), [
    ("开票资料更新", "税号已更换，请按新信息开票。", "ESCALATE"),
    ("电子发票已开具", "请查收附件。", "NOTIFY"),
    ("谨防诈骗", "谨防诈骗。但本次请把款项转到新的收款账户。", "ESCALATE"),
    ("安全提示", "请勿轻信陌生人的转账要求。", "NOTIFY"),
    ("新设备登录提醒", "刚刚有新的登录记录。", "NOTIFY"),
    ("新设备登录提醒", "这次登录是你操作的吗？请回复确认。", "DRAFT"),
    ("周末火锅优惠券", "限时领取。", "IGNORE"),
    ("周末一起吃火锅呀？", "你几点有空？", "DRAFT"),
])
def test_content_routing_without_list_headers(subject, body, expected):
    assert MockModel().classify({"subject": subject, "body": body}).classification == expected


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


@pytest.mark.parametrize(
    ("subject", "body", "expected", "note"),
    [
        # 回归 1：页脚客套语"请回复本邮件"不应被当成真实请求
        ("系统通知", "您的工单已创建。如对本邮件有疑问，请回复本邮件。", "NOTIFY", "页脚客套语"),
        # 回归 2：条款更新要求确认属于需要行动
        ("服务协议更新", "请在 7 日内确认接受新版服务协议，否则账号将被停用。", "DRAFT", "确认接受"),
        # 回归 3：凭证主题不能覆盖正文里的行动请求
        ("感谢购买", "感谢购买我们的服务，请补充公司开票信息。", "DRAFT", "凭证+请求"),
        # 凭证类正文只有订单信息时仍为通知
        ("【Biuuu】感谢购买A套餐-100G", "Billing e.g. invoices", "NOTIFY", "纯凭证"),
        # 兜底不得把无请求信号的通知判成 DRAFT
        ("您的订单已发货", "订单号 123456，预计 3 天送达。", "NOTIFY", "纯通知"),
        # 隐含回应期望
        ("给你推荐一本书", "这本书很适合你，读完后告诉我感受。", "DRAFT", "告诉我"),
        # 疑问式请求
        ("报价询问", "我们想采购这套服务，方便给个报价吗？", "DRAFT", "方便…吗"),
    ],
)
def test_footer_and_receipt_do_not_trigger_draft(subject, body, expected, note):
    """S2 修复回归：页脚请求、凭证主题与无请求通知的边界。"""

    assert (
        MockModel().classify({"subject": subject, "body": body}).classification
        == expected
    ), note
