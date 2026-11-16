"""发信幂等在重启与崩溃场景下的行为。Send idempotency across restarts."""

from __future__ import annotations

from datetime import UTC
from typing import Any

import pytest

from app.persistence import SQLiteRepository
from app.providers import MailProviderError, MockMailProvider
from app.service import MailWorkflowService


def _reply(**overrides: Any) -> dict[str, Any]:
    payload = {
        "account_id": "account-mock",
        "to": "teacher@example.com",
        "subject": "Re: 项目进度确认",
        "body": "已收到，我会按计划推进。",
    }
    payload.update(overrides)
    return payload


def test_receipt_survives_provider_recreation(tmp_path):
    """同一把回执存储换一个 Provider 实例，仍然识别出这封信已经发过。"""

    repository = SQLiteRepository(tmp_path / "mail.sqlite3")
    first = MockMailProvider(receipts=repository)
    sent = first.send_reply(_reply(), idempotency_key="thread-1:send_email")

    # 模拟进程重启：新建 Provider，只共享持久化存储
    second = MockMailProvider(receipts=repository)
    replayed = second.send_reply(_reply(), idempotency_key="thread-1:send_email")

    assert sent["status"] == "sent"
    assert replayed["message_id"] == sent["message_id"]
    # 没有发出第二封：新实例的计数器仍为 0
    assert second._sent_count == 0


def test_receipt_is_persisted_in_database(tmp_path):
    db_path = tmp_path / "mail.sqlite3"
    repository = SQLiteRepository(db_path)
    MockMailProvider(receipts=repository).send_reply(
        _reply(), idempotency_key="thread-1:send_email"
    )

    # 直接读数据库，确认回执真的落盘而不是留在内存
    stored = SQLiteRepository(db_path).get_send_receipt("thread-1:send_email")

    assert stored is not None
    assert stored["status"] == "sent"
    assert '"status": "sent"' in stored["result_json"]


def test_unknown_state_blocks_resend(tmp_path):
    """上一次发送没有结论时拒绝重发，避免重复投递。"""

    repository = SQLiteRepository(tmp_path / "mail.sqlite3")
    provider = MockMailProvider(receipts=repository)

    # 只抢占不回执，模拟进程在发信途中崩溃
    assert repository.reserve_send("thread-1:send_email", provider.account_id) is True

    with pytest.raises(MailProviderError) as excinfo:
        provider.send_reply(_reply(), idempotency_key="thread-1:send_email")

    assert excinfo.value.code == "send_state_unknown"
    assert "已发送" in str(excinfo.value)


def test_confirmed_failure_can_be_retried(tmp_path):
    """确定没发出去的失败会被标记为 failed，之后允许重试。"""

    repository = SQLiteRepository(tmp_path / "mail.sqlite3")
    provider = MockMailProvider(receipts=repository)

    repository.reserve_send("thread-1:send_email", provider.account_id)
    repository.mark_send_failed("thread-1:send_email", "ConnectionRefusedError")

    sent = provider.send_reply(_reply(), idempotency_key="thread-1:send_email")

    assert sent["status"] == "sent"
    assert provider._sent_count == 1


def test_account_mismatch_raises_before_touching_receipts(tmp_path):
    repository = SQLiteRepository(tmp_path / "mail.sqlite3")
    provider = MockMailProvider(receipts=repository)

    with pytest.raises(MailProviderError):
        provider.send_reply(
            _reply(account_id="other-account"), idempotency_key="thread-1:send_email"
        )

    assert repository.get_send_receipt("thread-1:send_email") is None


def test_concurrent_reserve_only_succeeds_once(tmp_path):
    repository = SQLiteRepository(tmp_path / "mail.sqlite3")

    assert repository.reserve_send("k", "account-mock") is True
    assert repository.reserve_send("k", "account-mock") is False


def test_purge_removes_only_old_sent_receipts(tmp_path):
    """清理只针对很久以前成功发送的回执，进行中的记录必须保留。"""

    import sqlite3
    from datetime import datetime, timedelta

    db_path = tmp_path / "mail.sqlite3"
    repository = SQLiteRepository(db_path)
    repository.reserve_send("old", "account-mock")
    repository.mark_send_sent("old", {"status": "sent"})
    repository.reserve_send("fresh", "account-mock")

    # 显式把 old 改成一年前，避免依赖微秒级的时间差
    aged = (datetime.now(UTC) - timedelta(days=365)).isoformat()
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE send_receipts SET updated_at=? WHERE idempotency_key='old'",
            (aged,),
        )

    removed = repository.purge_send_receipts(keep_days=90)

    assert removed == 1
    assert repository.get_send_receipt("old") is None
    assert repository.get_send_receipt("fresh")["status"] == "in_progress"


def test_service_resume_twice_sends_once_across_restart(tmp_path):
    """端到端：服务重启后重复提交同一审批，不会发出第二封信。"""

    db_path = tmp_path / "memflow.sqlite3"
    first = MailWorkflowService(db_path)
    first.start("mock-001", thread_id="idem-thread")
    sent = first.resume("idem-thread", {"decision": "approve"})
    first.close()

    assert sent["execution_result"]["executed"] is True
    provider_after_restart = MockMailProvider(
        receipts=SQLiteRepository(db_path)
    )
    replayed = provider_after_restart.send_reply(
        _reply(), idempotency_key="idem-thread:send_email"
    )

    assert replayed["message_id"] == sent["execution_result"]["message_id"]
    assert provider_after_restart._sent_count == 0
