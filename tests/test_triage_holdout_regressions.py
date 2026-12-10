"""留出集暴露的分类缺陷，逐条锁成回归测试。

这些用例全部来自真实收件箱（已脱敏），每一条都对应一次真实误判：
留出集评测发现 → 定位根因 → 修规则 → 在此固定，防止再次退化。

标注依据：``docs/benchmarks/labeling_guide.md``。
"""

from __future__ import annotations

import pytest

from app.mock_model import MockModel, _strip_boilerplate
from app.risk import has_high_risk_content


@pytest.fixture(scope="module")
def model() -> MockModel:
    return MockModel()


def classify(model: MockModel, subject: str, body: str, **headers):
    return model.classify(
        {
            "subject": subject,
            "body": body,
            "from": headers.get("from", ""),
            "precedence": "",
            "list_id": "",
            "list_unsubscribe": "",
            "auto_submitted": "",
        }
    )


# ---------------------------------------------------------------------------
# 一、祈使句不等于请求
# ---------------------------------------------------------------------------


def test_instruction_houskeeping_is_not_a_request(model: MockModel):
    """「请忽略本邮件」是说明，不是请求——早期裸匹配「请」导致通知被判 DRAFT。"""

    result = classify(
        model,
        "Razer ID：2 步验证",
        "请使用以下代码验证你的账户：482913。如果你没有提出该请求，请忽略本邮件。",
        **{"from": "no.reply@razer.com"},
    )
    assert result.classification == "NOTIFY"


def test_marketing_plea_is_not_a_request(model: MockModel):
    """「请不要离我而去」是营销话术，不是让用户回复。"""

    result = classify(
        model,
        "超级会员服务已过期",
        "您的超级会员服务已于2026-06-03到期，会员特权已关闭，请不要离我而去TAT 立即续费",
        **{"from": "music@tencent.com"},
    )
    assert result.classification == "NOTIFY"


def test_utility_notice_with_instruction_is_not_draft(model: MockModel):
    """物业停水通知要求"提前储备用水"，是告知而非请求回复。"""

    result = classify(
        model,
        "关于9月24日小区停水检修的通知",
        "因小区供水管道需要检修，计划于9月24日8:00至15:00暂停部分楼栋生活用水。"
        "请相关住户提前储备必要的生活用水，并在停水期间关闭家中水龙头及用水设备。",
        **{"from": "209569093@qq.com"},
    )
    assert result.classification == "NOTIFY"


@pytest.mark.parametrize(
    ("subject", "body"),
    [
        ("项目进度确认", "请回复本周项目进度，并确认周五前能否提交演示版本。"),
        ("交付时间询问", "请问这批功能什么时候能交付？"),
        ("团建报名", "下周五团建，请在群里回复是否参加。"),
        ("约定吃早饭", "明天早上要不要一起吃个包子铺？"),
        ("会议邀请", "诚挚邀请您参加9月25日的技术交流会，请确认是否出席。"),
    ],
)
def test_genuine_requests_still_become_draft(model: MockModel, subject: str, body: str):
    """收窄请求判据后，真实请求仍必须判为 DRAFT。"""

    assert classify(model, subject, body).classification == "DRAFT"


def test_strip_boilerplate_removes_unsubscribe_sentence():
    cleaned = _strip_boilerplate("你好。此邮件发给 a@b.com，如果不希望再收到请退订。")
    assert "退订" not in cleaned


# ---------------------------------------------------------------------------
# 二、社交推送与内容推广属于 IGNORE
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("subject", "body", "sender"),
    [
        (
            "gonv08，看看 Instagram 上的新鲜事吧",
            "Facebook kana_momonogi 和其他用户分享了 30 张照片。打开 Instagram",
            "no-reply@mail.instagram.com",
        ),
        (
            "gonv08，在动态中查看 fordtsoi 和更多账户",
            "Facebook 待发现的新用户 根据你的兴趣推荐的账户：为你推荐",
            "follow-suggestions@mail.instagram.com",
        ),
        (
            "第7赛季正式上线！",
            "THE FINALS第7赛季正式打响！领取免费奖励，体验新地图。",
            "noreply@embark.email",
        ),
        ("Steam 秋季特卖现已盛大开幕！", "省 70%！限时特惠", "noreply@steampowered.com"),
    ],
)
def test_social_and_promo_pushes_are_ignored(
    model: MockModel, subject: str, body: str, sender: str
):
    """社交动态与内容推广既不需要行动也不需要知晓，应判 IGNORE。

    早期一律按「自动推送 ⇒ NOTIFY」处理，把大量推送当成待办通知。
    """

    assert classify(model, subject, body, **{"from": sender}).classification == "IGNORE"


# ---------------------------------------------------------------------------
# 三、营销词只在主题里判定
# ---------------------------------------------------------------------------


def test_coupon_mentioned_in_body_does_not_make_it_an_ad(model: MockModel):
    """发货延迟通知里提到补偿优惠券，仍是交易通知，不是广告。"""

    result = classify(
        model,
        "3553451083",
        "您购买的无线蓝牙耳机因仓库调拨暂时无法发出，预计10月2日发货。"
        "我们将向您的账户发放一张20元无门槛优惠券。",
        **{"from": "209569093@qq.com"},
    )
    assert result.classification == "NOTIFY"


# ---------------------------------------------------------------------------
# 四、凭据失守必须判为高风险
# ---------------------------------------------------------------------------


def test_credential_compromise_is_high_risk():
    """「其他用户可能已访问你的账户」是凭据风险，必须人工处理。"""

    assert has_high_risk_content(
        "Microsoft 帐户安全警报",
        "我们认为其他用户可能已访问 Microsoft 帐户。如果发生该情况，"
        "我们将要求你使用安全质询验证你的身份，然后在下次登录时更改密码。",
    )


@pytest.mark.parametrize(
    ("subject", "body"),
    [
        (
            "Steam 上有新的登录操作",
            "来自您的帐户 ermengmeng1 登录地点：Korla。"
            "如果以上详情看起来很熟悉，您可以安心地忽略此邮件。否则，请立即重置密码。",
        ),
        ("警惕7类高发诈骗邮件", "近期诈骗邮件高发，请勿轻信，切勿随意转账。"),
        ("您的 EA 安全代码：536526", "您的验证码为 536526。"),
    ],
)
def test_security_notices_are_not_high_risk(subject: str, body: str):
    """登录告知、反诈提醒、验证码都不是高风险——避免凭据规则扩大化误伤。"""

    assert has_high_risk_content(subject, body) is False
