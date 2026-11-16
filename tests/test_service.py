"""测试阶段1服务和跨进程式恢复。Tests for the stage 1 workflow service."""

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.persistence import SQLiteRepository
from app.providers import MailProviderError, MockMailProvider
from app.service import MailWorkflowService


def test_pending_graph_resumes_after_service_recreation(tmp_path):
    db_path = tmp_path / "memflow.sqlite3"
    first = MailWorkflowService(db_path)
    paused = first.start("mock-001", thread_id="restart-thread")
    assert paused.get("__interrupt__")
    first.close()

    second = MailWorkflowService(db_path)
    final = second.resume("restart-thread", {"decision": "approve"})
    second.close()

    assert final["execution_result"]["executed"] is True
    assert SQLiteRepository(db_path).get_run("restart-thread")["status"] == "completed"


def test_edited_draft_creates_persistent_candidate_memory(tmp_path):
    db_path = tmp_path / "memflow.sqlite3"
    with MailWorkflowService(db_path) as service:
        service.start("mock-001", thread_id="edited-thread")
        final = service.resume(
            "edited-thread",
            {
                "decision": "approve",
                "edited_draft": "王老师您好，周五前提交。",
            },
        )

    memories = SQLiteRepository(db_path).list_memories(account_id="account-mock")
    candidates = [item for item in memories if item["status"] == "candidate"]
    assert final["draft"] == "王老师您好，周五前提交。"
    assert len(candidates) == 1
    assert "周五前提交" in candidates[0]["content"]


def test_rejected_task_never_executes_send(tmp_path):
    with MailWorkflowService(tmp_path / "memflow.sqlite3") as service:
        service.start("mock-001", thread_id="rejected-thread")
        final = service.resume(
            "rejected-thread",
            {"decision": "reject", "feedback": "暂不回复"},
        )
        task = service.repository.get_approval("rejected-thread")

    assert final["execution_result"]["executed"] is False
    assert task["status"] == "rejected"


def test_ignore_email_finishes_without_approval_task(tmp_path):
    with MailWorkflowService(tmp_path / "memflow.sqlite3") as service:
        final = service.start("mock-002", thread_id="ignore-thread")

        assert final["classification"] == "IGNORE"
        assert service.repository.list_pending_approvals() == []



def test_concurrent_starts_create_one_pending_approval(tmp_path):
    with MailWorkflowService(tmp_path / "memflow.sqlite3") as service:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(
                    lambda index: service.start(
                        "mock-001", thread_id=f"concurrent-{index}"
                    ),
                    range(4),
                )
            )
        runs = service.repository.list_runs()
        approvals = service.repository.list_pending_approvals()

    assert len({result["thread_id"] for result in results}) == 1
    assert len(runs) == 1
    assert len(approvals) == 1


class _CountingProvider(MockMailProvider):
    """统计真实发信次数，并故意放慢以便让并发请求形成竞争窗口。"""

    def __init__(self, *, delay: float = 0.0) -> None:
        super().__init__()
        self.send_calls = 0
        self.delay = delay
        self._lock = threading.Lock()

    def send_reply(self, reply, *, idempotency_key):
        with self._lock:
            self.send_calls += 1
        if self.delay:
            time.sleep(self.delay)
        return super().send_reply(reply, idempotency_key=idempotency_key)


class _FailingOnceProvider(_CountingProvider):
    """首次发信失败，用于验证审批可以退回 pending 后重试。"""

    def send_reply(self, reply, *, idempotency_key):
        with self._lock:
            self.send_calls += 1
        if self.send_calls == 1:
            raise MailProviderError("模拟网络中断", code="connection_failed")
        return MockMailProvider.send_reply(self, reply, idempotency_key=idempotency_key)


def test_concurrent_resume_sends_reply_exactly_once(tmp_path):
    provider = _CountingProvider(delay=0.25)
    with MailWorkflowService(tmp_path / "memflow.sqlite3", provider=provider) as service:
        service.start("mock-001", thread_id="race-thread")
        barrier = threading.Barrier(4)

        def approve(_: int) -> str:
            barrier.wait()
            try:
                service.resume("race-thread", {"decision": "approve"})
                return "approved"
            except ValueError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(approve, range(4)))

        task = service.repository.get_approval("race-thread")

    assert outcomes.count("approved") == 1
    assert outcomes.count("conflict") == 3
    assert provider.send_calls == 1
    assert task["status"] == "approved"


def test_failed_send_releases_claim_so_user_can_retry(tmp_path):
    provider = _FailingOnceProvider()
    with MailWorkflowService(tmp_path / "memflow.sqlite3", provider=provider) as service:
        service.start("mock-001", thread_id="retry-thread")

        with pytest.raises(MailProviderError):
            service.resume("retry-thread", {"decision": "approve"})
        after_failure = service.repository.get_approval("retry-thread")

        final = service.resume("retry-thread", {"decision": "approve"})
        after_retry = service.repository.get_approval("retry-thread")

    assert after_failure["status"] == "pending"
    assert final["execution_result"]["executed"] is True
    assert after_retry["status"] == "approved"
    assert provider.send_calls == 2


def test_stale_processing_claim_is_recovered_on_restart(tmp_path):
    db_path = tmp_path / "memflow.sqlite3"
    first = MailWorkflowService(db_path)
    first.start("mock-001", thread_id="stale-thread")
    first.close()

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE approval_tasks SET status='processing' WHERE thread_id='stale-thread'"
        )

    second = MailWorkflowService(db_path)
    recovered = second.repository.get_approval("stale-thread")
    visible = second.repository.list_pending_approvals()
    final = second.resume("stale-thread", {"decision": "reject"})
    second.close()

    assert recovered["status"] == "pending"
    assert [task["thread_id"] for task in visible] == ["stale-thread"]
    assert final["execution_result"]["executed"] is False
