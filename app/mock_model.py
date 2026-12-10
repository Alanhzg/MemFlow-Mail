"""可重复运行的本地模拟模型。Repeatable local substitute for an external model API."""

from __future__ import annotations

import re
from typing import Any

from app.risk import has_high_risk_content
from app.schemas import DraftResult, TriageResult


class MockModel:
    """Classify and draft with deterministic rules, without network access."""

    def classify(self, email: dict[str, Any]) -> TriageResult:
        text = f"{email.get('subject', '')} {email.get('body', '')}".lower()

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

        if has_high_risk_content(
            str(email.get("subject", "")), str(email.get("body", ""))
        ):
            return TriageResult(
                classification="ESCALATE",
                risk_level="high",
                reason="邮件涉及敏感或高风险事项",
            )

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
        subject = str(email.get("subject", "")).lower()
        # 排除"请回复本邮件"这类页脚客套语，它不是真的要求回信
        replies_to_self = re.search(r"请回复(?:本|此|该)?邮(?:件|箱)", text)
        asks_for_reply = (
            re.search(
                r"请(?:直接|尽快)?回复|能否回复|可以回复|请回信"
                r"|请.{0,8}(?:确认接受|同意|签署)",
                text,
            )
            and not replies_to_self
        )
        if (asks_for_reply and not explicitly_no_reply and not is_bulk_message
                and str(email.get("auto_submitted", "")).lower() in {"", "no"}):
            return TriageResult(
                classification="DRAFT", risk_level="medium", reason="来信明确请求回复",
            )
        # 主题表明是凭证/通知，但正文若明确要求用户行动，则不能一律降级为 NOTIFY
        needs_action_in_body = bool(
            re.search(
                r"请.{0,12}(?:补充|提供|提交|补交|回填|上传|确认接受|签署)", text
            )
        )
        # 交易凭证类：正文通常只有订单信息，按凭证处理而不是要求回复
        subject_is_receipt_or_notice = bool(
            re.search(
                r"收据|电子发票已开具|感谢(?:您的)?购买|一次性代码|登录提醒|好友申请"
                r"|(?:条款|服务协议).*更新|更新.*(?:条款|服务协议)",
                subject,
            )
        )
        # 凭证类判定：正文常含 HTML 残留的零散字符，不能只看有没有"请"字，
        # 要看是否存在真正的请求句式（请+动作 / 麻烦 / 需要你）。
        has_real_request = bool(
            re.search(
                r"请(?:你|您)?(?:回复|确认|补充|提供|提交|补交|回填|上传|签署|尽快)"
                r"|麻烦(?:你|您)?|需要(?:你|您)",
                text,
            )
        )
        receipt_only = bool(
            re.search(r"感谢(?:您的)?购买|收据|已开具", subject)
            and not has_real_request
        )
        if receipt_only:
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason="交易凭证，仅需保存备查",
            )
        is_safety_advice = bool(
            re.search(r"(?:警惕|谨防|当心).{0,16}诈骗|(?:请勿|切勿)轻信.{0,8}转账", text)
        )
        if (subject_is_receipt_or_notice and not needs_action_in_body) or is_safety_advice:
            return TriageResult(
                classification="NOTIFY", risk_level="low", reason="交易凭证、账户通知或安全提醒",
            )
        if re.search(r"限时优惠|特卖|促销|折扣|优惠券|看看.{0,24}新鲜事", subject):
            return TriageResult(
                classification="IGNORE", risk_level="low", reason="主题表明是营销或内容推广",
            )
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
        # 兜底不再无条件判 DRAFT：没有任何请求信号的通知类邮件归为 NOTIFY。
        # 原实现会把"订单已发货"这类纯通知也判成需要回复，导致无谓起草。
        has_request_signal = bool(
            re.search(
                r"请|麻烦|需要你|需要您|务必|能否|是否"
                r"|(?:方便|可以|能).{0,6}吗|给个|愿意|要不要|一起"
                # "告诉我 / 说一声 / 回复我"这类隐含的回应期望
                r"|告诉(?:我|你)|跟我说|回复(?:我|一下)|说一声|反馈(?:给|我)"
                r"|please|could you|can you|need you",
                text,
            )
        )
        if not has_request_signal:
            return TriageResult(
                classification="NOTIFY",
                risk_level="low",
                reason="邮件未提出具体请求，仅需查看",
            )
        return TriageResult(
            classification="DRAFT",
            risk_level="medium",
            reason="邮件包含需要回复的请求",
        )

    def draft(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        documents: list[dict[str, Any]] | None = None,
    ) -> DraftResult:
        usable_memories = [
            memory
            for memory in memories
            if memory.get("content")
            and memory.get("memory_type", "semantic") in {"semantic", "episodic"}
            and memory.get("evidence_group") in {"relevant", "general_preference"}
        ]
        preference_text = " ".join(str(memory["content"]) for memory in usable_memories)
        wants_formal = any(word in preference_text for word in ("正式", "严谨", "礼貌"))
        wants_casual = not wants_formal and any(
            word in preference_text for word in ("口语", "自然", "生活化", "轻松")
        )
        wants_deadline = any(
            word in preference_text for word in ("日期", "时间", "期限", "截止", "交付")
        )
        sender_name = email.get("from_name") or "您好"
        greeting = (
            f"尊敬的{sender_name}："
            if wants_formal
            else f"{sender_name}，你好！"
            if wants_casual
            else f"{sender_name}，您好！"
        )
        progress = f"已收到您关于“{email['subject']}”的邮件。"
        if wants_deadline:
            deadline = self._deadline_from_email(email)
            progress += (
                f"关于{deadline}提交的安排，我会按计划推进，并及时同步进展。"
                if deadline
                else "我会核对当前进度，并尽快回复明确的完成时间。"
            )
        else:
            progress += "我会按约定推进，并及时同步进展。"
        closing = "此致\n敬礼" if wants_formal else "谢谢！"
        applied_ids = [
            str(memory["memory_id"])
            for memory in usable_memories
            if memory.get("memory_id")
            and any(
                word in str(memory["content"])
                for word in (
                    "正式",
                    "严谨",
                    "礼貌",
                    "口语",
                    "自然",
                    "生活化",
                    "轻松",
                    "日期",
                    "时间",
                    "期限",
                    "截止",
                    "交付",
                )
            )
        ]
        return DraftResult(
            body=f"{greeting}\n\n{progress}\n\n{closing}",
            provider="mock",
            applied_memory_ids=applied_ids,
        )

    def draft_stream(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        *,
        metadata_sink: dict[str, Any] | None = None,
        documents: list[dict[str, Any]] | None = None,
    ):
        """按句切分输出，模拟真实模型的增量流。

        Mock 没有真实的 token 流，但接口一致才能让上层（节点与 SSE 端点）
        在 Mock 与 DeepSeek 下走同一条代码路径，避免只在真实模型上才暴露问题。

        ``metadata_sink`` 由调用方传入，流结束时写入 ``applied_memory_ids``
        与 ``usage``。这样两条路径共用同一份筛选逻辑，不会各自漂移。
        """

        result = self.draft(email, memories)
        if metadata_sink is not None:
            metadata_sink["applied_memory_ids"] = list(result.applied_memory_ids)
            metadata_sink["usage"] = (
                result.usage.model_dump() if result.usage is not None else None
            )
        buffer = ""
        for char in result.body:
            buffer += char
            if char in "。！？\n" and buffer.strip():
                yield buffer
                buffer = ""
        if buffer:
            yield buffer

    @staticmethod
    def _deadline_from_email(email: dict[str, Any]) -> str | None:
        text = f"{email.get('subject', '')} {email.get('body', '')}"
        patterns = (
            r"(?:本周|下周)?(?:周|星期)[一二三四五六日天](?:之前|以前|前)?",
            r"\d{1,2}月\d{1,2}日(?:之前|以前|前)?",
            r"(?:今天|明天|后天)(?:之前|以前|前)?",
        )
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(0)
        return None
