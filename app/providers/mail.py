"""邮箱领域接口和模拟实现。Mail provider protocol and mock implementation."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Protocol

from app.mock_data import MOCK_EMAILS


class MailProviderError(RuntimeError):
    """可安全展示给用户的邮箱 Provider 错误。"""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


class SendReceiptStore(Protocol):
    """记录发信回执，用于跨进程、跨重启的幂等控制。

    ``SQLiteRepository`` 与 :class:`InMemorySendReceipts` 都满足这个协议。
    """

    def get_send_receipt(self, idempotency_key: str) -> dict[str, Any] | None: ...
    def reserve_send(self, idempotency_key: str, account_id: str) -> bool: ...
    def mark_send_sent(self, idempotency_key: str, result: dict[str, Any]) -> None: ...
    def mark_send_failed(self, idempotency_key: str, error: str) -> None: ...
    def reopen_failed_send(self, idempotency_key: str) -> bool: ...


class InMemorySendReceipts:
    """仅在进程内保留回执，用于测试与未配置持久化仓库的场景。"""

    def __init__(self) -> None:
        self._rows: dict[str, dict[str, Any]] = {}

    def get_send_receipt(self, idempotency_key: str) -> dict[str, Any] | None:
        row = self._rows.get(idempotency_key)
        return dict(row) if row is not None else None

    def reserve_send(self, idempotency_key: str, account_id: str) -> bool:
        if idempotency_key in self._rows:
            return False
        self._rows[idempotency_key] = {
            "idempotency_key": idempotency_key,
            "account_id": account_id,
            "status": "in_progress",
            "result_json": None,
            "error": None,
        }
        return True

    def mark_send_sent(self, idempotency_key: str, result: dict[str, Any]) -> None:
        row = self._rows.setdefault(
            idempotency_key, {"idempotency_key": idempotency_key, "account_id": ""}
        )
        row.update(
            status="sent", result_json=json.dumps(result, ensure_ascii=False), error=None
        )

    def mark_send_failed(self, idempotency_key: str, error: str) -> None:
        row = self._rows.get(idempotency_key)
        if row is not None and row.get("status") == "in_progress":
            row.update(status="failed", error=error)

    def reopen_failed_send(self, idempotency_key: str) -> bool:
        row = self._rows.get(idempotency_key)
        if row is None or row.get("status") != "failed":
            return False
        row.update(status="in_progress", error=None)
        return True


class SendOnce:
    """按 ``idempotency_key`` 保护一次发送。

    规则只有两条：

    - 已经有成功回执，直接复用，不再发信；
    - 上一次发送没有结论（进程崩溃或超时），拒绝重发并提示人工确认。

    第二条是刻意的：无法确定是否已投递时，重复发送比停下来更糟。
    """

    def __init__(self, store: SendReceiptStore) -> None:
        self._store = store

    def before_send(self, idempotency_key: str, account_id: str) -> dict[str, Any] | None:
        """返回已有回执表示无需再发；返回 ``None`` 表示已抢到本次发送。"""

        receipt = self._store.get_send_receipt(idempotency_key)
        if receipt is not None:
            status = receipt.get("status")
            if status == "sent":
                payload = receipt.get("result_json")
                return json.loads(payload) if payload else {"status": "sent"}
            if status == "in_progress":
                raise MailProviderError(
                    "上一次发送没有结论（可能已经发出），请先到邮箱的已发送中确认，再决定是否重发。",
                    code="send_state_unknown",
                )
            if not self._store.reopen_failed_send(idempotency_key):
                raise MailProviderError(
                    "发送状态已变化，请刷新后重试。", code="send_state_conflict"
                )
            return None

        if not self._store.reserve_send(idempotency_key, account_id):
            raise MailProviderError(
                "同样的发送正在处理中，请稍后刷新确认。", code="send_in_progress"
            )
        return None

    def mark_sent(self, idempotency_key: str, result: dict[str, Any]) -> None:
        self._store.mark_send_sent(idempotency_key, result)

    def mark_failed(self, idempotency_key: str, error: str) -> None:
        self._store.mark_send_failed(idempotency_key, error)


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

    def __init__(self, *, receipts: SendReceiptStore | None = None) -> None:
        self._messages = {
            email["message_id"]: {"account_id": self.account_id, **deepcopy(email)}
            for email in MOCK_EMAILS.values()
        }
        self._send_once = SendOnce(receipts or InMemorySendReceipts())
        self._sent_count = 0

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
        existing = self._send_once.before_send(idempotency_key, self.account_id)
        if existing is not None:
            return deepcopy(existing)
        self._sent_count += 1
        result = {
            "provider": self.provider_name,
            "executed": True,
            "status": "sent",
            "message_id": f"mock-sent-{self._sent_count:03d}",
            "idempotency_key": idempotency_key,
        }
        self._send_once.mark_sent(idempotency_key, result)
        return deepcopy(result)
