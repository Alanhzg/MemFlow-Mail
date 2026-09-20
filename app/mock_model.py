"""可重复运行的本地模拟模型。Repeatable local substitute for an external model API."""

from __future__ import annotations

from typing import Any

from app.schemas import DraftResult, TriageResult


class MockModel:
    """Classify and draft with deterministic rules, without network access."""

    def classify(self, email: dict[str, Any]) -> TriageResult:
        # 固定关键词优先级保证每次运行得到相同结果。
        text = f"{email.get('subject', '')} {email.get('body', '')}".lower()

        # 高风险关键词最先判断，避免被普通通知规则提前命中。
        high_risk_words = (
            "password",
            "payment",
            "invoice",
            "contract",
            "bank account",
            "account number",
            "wire transfer",
            "transfer funds",
            "credentials",
            "付款",
            "合同",
            "账号",
            "转账",
        )
        if any(word in text for word in high_risk_words):
            return TriageResult(
                classification="ESCALATE",
                risk_level="high",
                reason="邮件涉及敏感或高风险事项",
            )
        if any(word in text for word in ("unsubscribe", "广告", "促销", "优惠")):
            return TriageResult(
                classification="IGNORE",
                risk_level="low",
                reason="邮件属于广告或低价值内容",
            )
        if any(word in text for word in ("系统通知", "notification", "状态更新")):
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason="邮件仅需通知，无须回复",
            )
        return TriageResult(
            classification="DRAFT",
            risk_level="medium",
            reason="邮件包含需要回复的请求",
        )

    def draft(self, email: dict[str, Any], memories: list[dict[str, Any]]) -> DraftResult:
        # 阶段0只验证流程，因此使用固定模板而非真实模型 API。
        sender_name = email.get("from_name") or "您好"
        preference = memories[0]["content"] if memories else "保持简洁、礼貌"
        body = (
            f"{sender_name}，您好！\n\n"
            f"已收到您关于“{email['subject']}”的邮件。我会按约定推进，并及时同步进展。\n\n"
            f"谢谢！\n\n（已应用偏好：{preference}）"
        )
        return DraftResult(body=body)
