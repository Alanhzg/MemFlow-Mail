"""侧边栏计数接口。Sidebar pending counts."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app

EVENT = {
    "title": "计数会议",
    "start_at": "2026-11-20T10:00:00+08:00",
    "end_at": "2026-11-20T11:00:00+08:00",
}


def test_summary_starts_at_zero(tmp_path):
    with TestClient(create_app(tmp_path / "summary.sqlite3")) as client:
        payload = client.get("/api/summary").json()

    assert payload == {"pending_approvals": 0, "pending_calendar": 0}


def test_summary_counts_match_pending_lists(tmp_path):
    """计数口径必须与列表一致，否则徽标数字和列表条数会对不上。"""

    with TestClient(create_app(tmp_path / "summary.sqlite3")) as client:
        for email_id in ("mock-001", "mock-004"):
            client.post("/api/runs", json={"email_id": email_id})
        client.post("/api/calendar/proposals", json={"action": "create", "event": EVENT})

        summary = client.get("/api/summary").json()
        approvals = client.get("/api/approvals").json()
        calendar = client.get("/api/calendar/approvals").json()

    assert summary["pending_approvals"] == len(approvals) == 2
    assert summary["pending_calendar"] == len(calendar) == 1


def test_summary_drops_after_decision(tmp_path):
    with TestClient(create_app(tmp_path / "summary.sqlite3")) as client:
        client.post("/api/runs", json={"email_id": "mock-001"})
        task = client.get("/api/approvals").json()[0]
        before = client.get("/api/summary").json()

        client.post(
            f"/api/approvals/{task['thread_id']}/decision",
            json={"decision": "reject", "feedback": "计数验证"},
        )
        after = client.get("/api/summary").json()

    assert before["pending_approvals"] == 1
    assert after["pending_approvals"] == 0


def test_summary_is_cheaper_than_the_full_list(tmp_path):
    """徽标只需要数字，响应体必须明显小于完整审批列表。"""

    with TestClient(create_app(tmp_path / "summary.sqlite3")) as client:
        for email_id in ("mock-001", "mock-004"):
            client.post("/api/runs", json={"email_id": email_id})

        summary = client.get("/api/summary")
        approvals = client.get("/api/approvals")

    assert len(summary.content) < len(approvals.content) / 4
    assert len(summary.content) < 200
