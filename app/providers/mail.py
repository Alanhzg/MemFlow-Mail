"""邮箱领域接口和模拟实现。Mail provider protocol and mock implementation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Protocol

from app.mock_data import MOCK_EMAILS


class MailProvider(Protocol):
    """阶段1使用的最小邮箱领域接口。"""

    def test_connection(self) -> dict[str, Any]: ...

    def fetch_messages(self, cursor: str | None = None) -> list[dict[str, Any]]: ...

    def get_message(self, external_id: str) -> dict[str, Any]: ...

    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]: ...


class MockMailProvider:
    """只在内存中读取和发送模拟邮件。"""

    def __init__(self) -> None:
        self._messages = {
            email["message_id"]: deepcopy(email) for email in MOCK_EMAILS.values()
        }
        self._sent: dict[str, dict[str, Any]] = {}

    def test_connection(self) -> dict[str, Any]:
        return {"ok": True, "provider": "mock"}

    def fetch_messages(self, cursor: str | None = None) -> list[dict[str, Any]]:
        del cursor
        return [deepcopy(email) for email in self._messages.values()]

    def get_message(self, external_id: str) -> dict[str, Any]:
        try:
            return deepcopy(self._messages[external_id])
        except KeyError as exc:
            raise KeyError(f"未找到模拟邮件：{external_id}") from exc

    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]:
        # 相同幂等键只产生一次模拟发送结果。
        if idempotency_key not in self._sent:
            self._sent[idempotency_key] = {
                "provider": "mock",
                "executed": True,
                "status": "sent",
                "message_id": f"mock-sent-{len(self._sent) + 1:03d}",
                "idempotency_key": idempotency_key,
            }
        return deepcopy(self._sent[idempotency_key])

