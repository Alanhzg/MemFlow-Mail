"""DeepSeek 个性化草稿模型。DeepSeek personalized draft model."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from app.mock_model import MockModel
from app.schemas import DraftResult, TokenUsage

logger = logging.getLogger(__name__)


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

    def _build_prompt(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        documents: list[dict[str, Any]] | None = None,
    ) -> str:
        """构建用户消息。流式与非流式共用，避免两份措辞漂移。"""
        relevant_memory_text = "\n".join(
            f"- {item.get('content', '')}"
            for item in memories
            if item.get("content") and item.get("evidence_group") == "relevant"
        ) or "- 暂无强相关偏好"
        general_preference_text = "\n".join(
            f"- {item.get('content', '')}"
            for item in memories
            if item.get("content")
            and item.get("evidence_group") == "general_preference"
        ) or "- 暂无通用偏好"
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
            f"与本次邮件强相关的记忆：\n{relevant_memory_text}\n\n"
            f"用户明确设置的通用偏好：\n{general_preference_text}\n\n"
            f"系统背景规则（不得降低安全等级）：\n{rule_text}"
        )
        if documents:
            # 只在确实检索到资料时追加：未配置白名单时 Prompt 与之前逐字相同，
            # 既有 Token 基线因此仍然可比。
            doc_text = "\n".join(
                f"- 《{item.get('title', '')}》：{item.get('snippet', '')}"
                for item in documents
            )
            prompt += (
                "\n\n可供参考的本地资料（仅在与来信直接相关时引用，"
                "不要照抄，也不要编造资料里没有的内容）：\n" + doc_text
            )
        return prompt

    @staticmethod
    def _system_prompt() -> str:
        return (
            "你是个人邮件助理。生成简洁、自然、与来信人和语境匹配的"
            "中文邮件回复，只返回最终正文。"
        )

    @staticmethod
    def _applied_memory_ids(memories: list[dict[str, Any]]) -> list[str]:
        """计算草稿实际引用的记忆 ID，流式与非流式共用同一规则。"""

        return [
            str(item["memory_id"])
            for item in memories
            if item.get("memory_id")
            and item.get("content")
            and item.get("evidence_group") in {"relevant", "general_preference"}
        ]

    def draft(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        documents: list[dict[str, Any]] | None = None,
    ) -> DraftResult:
        """结合发件人、邮件内容和可见记忆生成可直接发送的正文。"""

        prompt = self._build_prompt(email, memories, documents)
        warning = "DeepSeek 返回异常响应"
        for attempt in range(2):
            try:
                response = self._post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "thinking": {"type": "disabled"},
                        "messages": [
                            {
                                "role": "system",
                                "content": self._system_prompt(),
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
                usage = self._parse_usage(payload.get("usage"))
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                warning = self._http_failure_warning(status)
                if attempt == 0 and status in {408, 409, 425, 429, 500, 502, 503, 504}:
                    continue
                return self._safe_fallback(email, memories, warning)
            except httpx.RequestError:
                warning = "DeepSeek 网络连接或请求超时"
                if attempt == 0:
                    continue
                return self._safe_fallback(email, memories, warning)
            except (KeyError, IndexError, TypeError, ValueError):
                warning = "DeepSeek 返回了无法解析的响应"
                if attempt == 0:
                    continue
                return self._safe_fallback(email, memories, warning)
            if isinstance(content, str) and content.strip():
                return DraftResult(
                    body=content.strip(),
                    provider="deepseek",
                    usage=usage,
                    applied_memory_ids=[
                        str(item["memory_id"])
                        for item in memories
                        if item.get("memory_id")
                        and item.get("content")
                        and item.get("evidence_group")
                        in {"relevant", "general_preference"}
                    ],
                )
            warning = "DeepSeek 返回空草稿或内容被过滤"

        return self._safe_fallback(email, memories, warning)

    @staticmethod
    def _http_failure_warning(status: int) -> str:
        reasons = {
            400: "请求内容或参数被拒绝",
            401: "API Key 无效",
            402: "账户余额不足",
            403: "当前账户无权使用该模型",
            404: "模型或接口不存在",
            429: "请求过于频繁",
        }
        reason = reasons.get(status, "服务暂时不可用" if status >= 500 else "请求失败")
        return f"DeepSeek {reason}（HTTP {status}）"

    @staticmethod
    def _parse_usage(raw: Any) -> TokenUsage | None:
        """解析响应中的 usage 字段。

        无法解析时返回 ``None`` 而不是填 0——0 会污染"每封消耗多少 Token"
        的统计，让缺失数据看起来像"没花钱"。
        """

        if not isinstance(raw, dict):
            return None
        prompt = raw.get("prompt_tokens")
        completion = raw.get("completion_tokens")
        total = raw.get("total_tokens")
        cached = None
        details = raw.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached = details.get("cached_tokens")
        elif raw.get("prompt_cache_hit_tokens") is not None:
            cached = raw.get("prompt_cache_hit_tokens")

        def as_int(value: Any) -> int | None:
            return value if isinstance(value, int) and not isinstance(value, bool) else None

        parsed = TokenUsage(
            prompt_tokens=as_int(prompt),
            completion_tokens=as_int(completion),
            total_tokens=as_int(total),
            cached_tokens=as_int(cached),
        )
        if all(
            value is None
            for value in (
                parsed.prompt_tokens,
                parsed.completion_tokens,
                parsed.total_tokens,
            )
        ):
            return None
        return parsed

    def _safe_fallback(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        warning: str,
    ) -> DraftResult:
        logger.warning("DeepSeek draft fallback: %s", warning)
        fallback = super().draft(email, memories)
        return DraftResult(
            body=fallback.body,
            provider="mock",
            warning=f"{warning}，已改用本地安全模板，请在审批中心检查并修改。",
            applied_memory_ids=fallback.applied_memory_ids,
            # 本地模板不调用模型，没有 Token 消耗；None 表示"未发生"而非"消耗 0"
            usage=None,
        )

    def draft_stream(
        self,
        email: dict[str, Any],
        memories: list[dict[str, Any]],
        *,
        metadata_sink: dict[str, Any] | None = None,
        documents: list[dict[str, Any]] | None = None,
    ) -> Iterator[str]:
        """流式生成草稿正文，逐块产出文本增量。

        与 :meth:`draft` 的关键差异：这里不做重试与回退——增量已经推送给
        调用方，中途失败无法回收。调用方负责在异常时提示用户重新生成。

        ``metadata_sink`` 会在流结束时写入 ``usage`` 与
        ``applied_memory_ids``，供节点复用，避免在节点里重写筛选逻辑。

        实测（DeepSeek flash，本机）：首字节约 1.4s，非流式完整响应约 1.8s。
        """

        if metadata_sink is not None:
            metadata_sink.setdefault("applied_memory_ids", self._applied_memory_ids(memories))

        prompt = self._build_prompt(email, memories, documents)
        payload = {
            "model": self.model,
            "thinking": {"type": "disabled"},
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 800,
            "stream": True,
            # 让最后一个 chunk 携带 usage，否则流式路径拿不到 Token 数据
            "stream_options": {"include_usage": True},
        }
        with httpx.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout_seconds,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line or not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                usage = chunk.get("usage")
                if usage and metadata_sink is not None:
                    parsed = self._parse_usage(usage)
                    metadata_sink["usage"] = parsed.model_dump() if parsed else None
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                piece = delta.get("content")
                if piece:
                    yield piece


    def safe_configuration(self) -> dict[str, str]:
        """返回不包含 API Key 的模型配置，供健康检查展示。"""

        return {
            "provider": self.provider_name,
            "model": self.model,
            "base_url": self.base_url,
        }
