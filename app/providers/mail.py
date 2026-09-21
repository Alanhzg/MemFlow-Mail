"""邮箱领域接口和模拟实现。Mail provider protocol and mock implementation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Protocol

from app.mock_data import MOCK_EMAILS


class MailProviderError(RuntimeError):
    """可安全展示给用户的邮箱 Provider 错误。"""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


class MailProvider(Protocol):
    """阶段2统一邮箱接口；实现可以是 Mock、IMAP/SMTP 或其他服务。"""

    provider_name: str
    account_id: str

    def test_connection(self) -> dict[str, Any]: ...
    def fetch_messages(self, cursor: str | None = None) -> dict[str, Any]: ...
    def get_message(self, external_id: str) -> dict[str, Any]: ...
    def mark_as_read(self, external_id: str) -> None: ...
    def create_draft(self, reply: dict[str, Any]) -> str: ...
    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]: ...


class MockMailProvider:
    """只在内存中读取和发送模拟邮件。"""

    provider_name = "mock"
    account_id = "account-mock"

    def __init__(self) -> None:
        self._messages = {
            email["message_id"]: {"account_id": self.account_id, **deepcopy(email)}
            for email in MOCK_EMAILS.values()
        }
        self._sent: dict[str, dict[str, Any]] = {}

    def test_connection(self) -> dict[str, Any]:
        return {"ok": True, "provider": self.provider_name}

    def fetch_messages(self, cursor: str | None = None) -> dict[str, Any]:
        del cursor
        return {
            "messages": [deepcopy(email) for email in self._messages.values()],
            "cursor": None,
        }

    def get_message(self, external_id: str) -> dict[str, Any]:
        try:
            return deepcopy(self._messages[external_id])
        except KeyError as exc:
            raise KeyError(f"未找到模拟邮件：{external_id}") from exc

    def mark_as_read(self, external_id: str) -> None:
        if external_id not in self._messages:
            raise KeyError(f"未找到模拟邮件：{external_id}")

    def create_draft(self, reply: dict[str, Any]) -> str:
        del reply
        return "mock-draft"

    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]:
        if reply.get("account_id", self.account_id) != self.account_id:
            raise MailProviderError("审批任务与当前邮箱不匹配。", code="account_mismatch")
        # 相同幂等键只产生一次模拟发送结果。
        if idempotency_key not in self._sent:
            self._sent[idempotency_key] = {
                "provider": self.provider_name,
                "executed": True,
                "status": "sent",
                "message_id": f"mock-sent-{len(self._sent) + 1:03d}",
                "idempotency_key": idempotency_key,
            }
        return deepcopy(self._sent[idempotency_key])
