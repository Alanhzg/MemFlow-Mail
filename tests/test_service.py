"""测试阶段1服务和跨进程式恢复。Tests for the stage 1 workflow service."""

from concurrent.futures import ThreadPoolExecutor

from app.persistence import SQLiteRepository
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