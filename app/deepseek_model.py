"""DeepSeek 个性化草稿模型。DeepSeek personalized draft model."""

from __future__ import annotations

from typing import Any, Callable

import httpx

from app.mock_model import MockModel
from app.schemas import DraftResult


class ModelProviderError(RuntimeError):
    """不包含 API Key 的外部模型调用错误。"""


class DeepSeekModel(MockModel):
    """保留确定性安全分类，只使用 DeepSeek 生成个性化回复草稿。"""

    provider_name = "deepseek"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "deepseek-flash",
        base_url: str = "https://api.deepseek.com",
        timeout_seconds: float = 45,
        post: Callable[..., Any] | None = None,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._post = post or httpx.post

    def draft(self, email: dict[str, Any], memories: list[dict[str, Any]]) -> DraftResult:
        """结合发件人、邮件内容和可见记忆生成可直接发送的正文。"""

        memory_text = "\n".join(
            f"- {item.get('content', '')}"
            for item in memories
            if item.get("content") and item.get("evidence_group") != "background_rule"
        ) or "- 暂无强相关偏好"
        rule_text = "\n".join(
            f"- {item.get('content', '')}"
            for item in memories
            if item.get("content") and item.get("evidence_group") == "background_rule"
        ) or "- 暂无额外背景规则"
        sender = email.get("from_name") or email.get("from") or "对方"
        prompt = (
            "请为下面这封邮件生成回复正文。根据发件人称呼、来信语气和内容调整措辞，"
            "遵守用户偏好。不要编造尚未提供的事实、日期或承诺；信息不足时使用审慎表达。"
            "只输出可直接发送的邮件正文，不要输出标题、Markdown、解释、括号备注或思考过程。\n\n"
            f"发件人：{sender}\n"
            f"主题：{email.get('subject', '')}\n"
            f"正文：\n{email.get('body', '')}\n\n"
            f"强相关用户偏好：\n{memory_text}\n\n"
            f"系统背景规则（不得降低安全等级）：\n{rule_text}"
        )
        # DeepSeek 偶尔会成功返回但正文为空；仅对这种情况自动重试一次。
        for _attempt in range(2):
            try:
                response = self._post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        # 邮件草稿只需要最终正文，关闭思考模式可避免推理耗尽输出额度。
                        "thinking": {"type": "disabled"},
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "你是个人邮件助理。生成简洁、自然、与来信人和语境匹配的"
                                    "中文邮件回复，只返回最终正文。"
                                ),
                            },
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.3,
                        "max_tokens": 800,
                        "stream": False,
                    },
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                payload = response.json()
                content = payload["choices"][0]["message"]["content"]
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
                raise ModelProviderError(
                    "DeepSeek 草稿生成失败，请检查 API Key、余额、模型名称和网络连接。"
                ) from exc
            if isinstance(content, str) and content.strip():
                return DraftResult(body=content.strip(), provider="deepseek")

        # 连续空响应时保留流程可用，但必须明确告诉用户当前是本地模板。
        fallback = super().draft(email, memories)
        return DraftResult(
            body=fallback.body,
            provider="mock",
            warning="DeepSeek 连续两次返回空草稿，已改用本地安全模板，请在审批中心检查并修改。",
        )

    def safe_configuration(self) -> dict[str, str]:
        """返回不包含 API Key 的模型配置，供健康检查展示。"""

        return {
            "provider": self.provider_name,
            "model": self.model,
            "base_url": self.base_url,
        }
