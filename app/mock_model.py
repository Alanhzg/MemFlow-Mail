"""可重复运行的本地模拟模型。Repeatable local substitute for an external model API."""

from __future__ import annotations

import re
from typing import Any

from app.schemas import DraftResult, TriageResult


class MockModel:
    """Classify and draft with deterministic rules, without network access."""

    def classify(self, email: dict[str, Any]) -> TriageResult:
        # 固定关键词优先级保证每次运行得到相同结果。
        text = f"{email.get('subject', '')} {email.get('body', '')}".lower()

        # 验证码和一次性口令只需要用户查看，不应生成回复或进入发送审批。
        verification_words = (
            "验证码",
            "安全代码",
            "登录代码",
            "校验码",
            "动态口令",
            "一次性密码",
            "verification code",
            "security code",
            "login code",
            "authentication code",
            "one-time code",
            "one time code",
            "one-time password",
            "one time password",
            "passcode",
            "otp",
        )
        has_short_code = re.search(r"(?<!\d)\d{4,8}(?!\d)", text) is not None
        if has_short_code and any(word in text for word in verification_words):
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason="邮件包含验证码或一次性安全代码，仅需查看，无须回复",
            )

        # 明确的群发头或“无需回复”说明优先于内容风险分类：这类邮件只需查看，
        # 不应生成回复，更不应因为正文中的付款、合同等词进入人工发送审批。
        precedence = str(email.get("precedence", "")).lower()
        is_bulk_message = (
            precedence in {"bulk", "list", "junk"}
            or bool(email.get("list_id"))
            or bool(email.get("list_unsubscribe"))
        )
        no_reply_phrases = (
            "无需回复",
            "无须回复",
            "不需要回复",
            "不用回复",
            "不必回复",
            "请勿回复",
            "勿回复",
            "no reply needed",
            "no reply is needed",
            "no reply required",
            "no reply is required",
            "no need to reply",
            "no need to respond",
            "do not reply",
            "please don't reply",
            "please do not reply",
            "this mailbox is not monitored",
            "this email address is not monitored",
        )
        explicitly_no_reply = any(phrase in text for phrase in no_reply_phrases)
        if is_bulk_message or explicitly_no_reply:
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason=(
                    "邮件属于群发内容，仅需查看，无须回复"
                    if is_bulk_message
                    else "邮件明确说明无需回复，仅需查看"
                ),
            )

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

        # 同时参考自动发件地址、邮件头和系统页脚，避免只凭平台名称误判。
        sender = str(email.get("from", "")).lower()
        automated_sender_words = (
            "no-reply",
            "noreply",
            "do-not-reply",
            "donotreply",
            "notification",
            "notifications",
            "follow-suggestions",
            "mailer-daemon",
        )
        auto_submitted = str(email.get("auto_submitted", "")).lower()
        has_automatic_header = (
            auto_submitted not in {"", "no"}
            or precedence == "auto_reply"
        )
        automated_footer_words = (
            "此邮件发给",
            "如果不希望再收到",
            "请勿回复此邮件",
            "this email was sent to",
            "please do not reply",
            "do not reply to this email",
            "unsubscribe from these emails",
        )
        automated_content_words = (
            "系统推送",
            "系统自动发送",
            "你可能有",
            "条通知未读",
            "为你推荐",
            "recommended for you",
            "suggested accounts",
        )
        looks_like_automatic_message = (
            has_automatic_header
            or (
                any(word in sender for word in automated_sender_words)
                and (
                    any(word in text for word in automated_footer_words)
                    or any(word in text for word in automated_content_words)
                    or bool(email.get("list_unsubscribe"))
                )
            )
        )
        if looks_like_automatic_message:
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason="邮件由系统自动推送，仅需查看，无须回复",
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
        # 未配置外部模型时使用固定模板，保证流程可重复测试。
        sender_name = email.get("from_name") or "您好"
        body = (
            f"{sender_name}，您好！\n\n"
            f"已收到您关于“{email['subject']}”的邮件。我会按约定推进，并及时同步进展。\n\n"
            "谢谢！"
        )
        return DraftResult(body=body, provider="mock")
