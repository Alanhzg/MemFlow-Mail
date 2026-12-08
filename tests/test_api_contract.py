"""接口契约快照测试。Guard the HTTP contract against silent field drift.

这份快照记录每个接口返回体的完整字段路径与类型，不含具体值。
后端新增或删除字段、改变字段类型时测试会变红，需要显式确认后再更新快照：

    pytest tests/test_api_contract.py --update-contract

它同时是 `response_model` 的安全网：如果某个响应模型漏声明字段，
FastAPI 会把该字段从响应里删掉，这里会立刻发现。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.mock_model import MockModel
from tests.conftest import write_contract_snapshot

SNAPSHOT = Path(__file__).parent / "fixtures" / "api_contract.json"


def _shape(value: Any) -> Any:
    """把返回体归纳成可比较的形状，排除具体值。"""

    if isinstance(value, dict):
        return {key: _shape(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        if not value:
            return "list<empty>"
        merged: dict[str, Any] = {}
        fallback = None
        for item in value:
            shaped = _shape(item)
            if isinstance(shaped, dict):
                for key, inner in shaped.items():
                    merged.setdefault(key, inner)
            elif fallback is None:
                fallback = shaped
        return [merged] if merged else [fallback]
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    return type(value).__name__


def _record(seen: dict[str, Any], name: str, response) -> None:
    status = response.status_code
    entry: dict[str, Any] = {"status": status}
    if status == 204:
        seen[name] = entry
        return
    body = response.json()
    if status < 400:
        entry["body"] = _shape(body)
    else:
        entry["error"] = _shape(body)
    seen[name] = entry


def _collect(db_path: Path) -> dict[str, Any]:
    """跑完一整轮真实业务流程，记录每个接口的返回形状。"""

    seen: dict[str, Any] = {}
    # 显式注入 Mock 模型：契约快照描述的是"响应结构"。若跟随本地 .env
    # 使用真实 DeepSeek，快照会带上具体 usage 值，在无 .env 的 CI 上必然失败。
    with TestClient(create_app(db_path, model=MockModel())) as client:
        _record(seen, "health", client.get("/api/health"))
        _record(seen, "summary", client.get("/api/summary"))
        _record(seen, "mail_account_unbound", client.get("/api/mail/account"))
        _record(seen, "mail_account_test_unbound", client.post("/api/mail/account/test"))
        _record(seen, "mail_sync_unbound", client.post("/api/mail/sync"))
        _record(seen, "messages", client.get("/api/messages"))
        _record(seen, "messages_search", client.get("/api/messages", params={"query": "项目"}))
        _record(seen, "messages_paged", client.get("/api/messages", params={"offset": 2, "limit": 2}))

        # 四种路由都会走到不同分支，合起来覆盖 state 里的多数字段。
        for email_id in ("mock-001", "mock-002", "mock-003", "mock-004"):
            _record(seen, f"run_start__{email_id}", client.post("/api/runs", json={"email_id": email_id}))
        _record(seen, "run_start_unknown", client.post("/api/runs", json={"email_id": "nope"}))
        _record(seen, "runs_list", client.get("/api/runs"))
        _record(seen, "runs_list_paged", client.get("/api/runs", params={"offset": 1, "limit": 2}))
        _record(seen, "runs_list_invalid_limit", client.get("/api/runs", params={"limit": 0}))

        runs = {
            item["email_id"]: item["thread_id"]
            for item in client.get("/api/runs").json()["items"]
        }
        for email_id, thread_id in runs.items():
            _record(seen, f"run_get__{email_id}", client.get(f"/api/runs/{thread_id}"))
        _record(seen, "run_get_unknown", client.get("/api/runs/thread-unknown"))

        _record(seen, "approvals_list", client.get("/api/approvals"))
        for task in client.get("/api/approvals").json():
            decision = "reject" if task["request"]["action"] == "manual_review" else "approve"
            _record(
                seen,
                f"approval_decide_{decision}",
                client.post(
                    f"/api/approvals/{task['thread_id']}/decision",
                    json={"decision": decision, "feedback": "契约快照"},
                ),
            )
            break
        _record(
            seen,
            "approval_decide_twice",
            client.post(f"/api/approvals/{task['thread_id']}/decision", json={"decision": "approve"}),
        )
        _record(
            seen,
            "approval_decide_unknown",
            client.post("/api/approvals/thread-unknown/decision", json={"decision": "approve"}),
        )
        _record(
            seen,
            "approval_decide_invalid",
            client.post(f"/api/approvals/{task['thread_id']}/decision", json={"decision": "maybe"}),
        )

        _record(seen, "memories_list", client.get("/api/memories"))
        _record(seen, "memories_list_paged", client.get("/api/memories", params={"offset": 0, "limit": 1}))
        _record(seen, "memories_list_invalid_limit", client.get("/api/memories", params={"limit": 0}))
        _record(
            seen,
            "memory_create",
            client.post(
                "/api/memories",
                json={"memory_type": "semantic", "content": "契约快照偏好", "scope": "global"},
            ),
        )
        created = client.post(
            "/api/memories",
            json={"memory_type": "procedural", "content": "契约快照规则", "scope": "account"},
        ).json()
        _record(
            seen,
            "memory_update",
            client.patch(f"/api/memories/{created['memory_id']}", json={"importance": 0.8}),
        )
        _record(seen, "memory_delete", client.delete(f"/api/memories/{created['memory_id']}"))
        _record(seen, "memory_update_unknown", client.patch("/api/memories/mem-nope", json={"importance": 0.5}))

        _record(seen, "calendar_events_empty", client.get("/api/calendar/events"))
        _record(
            seen,
            "calendar_free_slots",
            client.get(
                "/api/calendar/free-slots",
                params={
                    "start": "2026-11-20T08:00:00+08:00",
                    "end": "2026-11-21T08:00:00+08:00",
                    "duration_minutes": 60,
                },
            ),
        )
        _record(
            seen,
            "calendar_propose",
            client.post(
                "/api/calendar/proposals",
                json={
                    "action": "create",
                    "event": {
                        "title": "契约快照会议",
                        "start_at": "2026-11-20T10:00:00+08:00",
                        "end_at": "2026-11-20T11:00:00+08:00",
                        "attendees": ["teacher@example.com"],
                    },
                },
            ),
        )
        _record(seen, "calendar_approvals_list", client.get("/api/calendar/approvals"))
        for task in client.get("/api/calendar/approvals").json():
            _record(
                seen,
                "calendar_decide",
                client.post(
                    f"/api/calendar/approvals/{task['task_id']}/decision",
                    json={"decision": "approve"},
                ),
            )
            break
        _record(seen, "calendar_events_filled", client.get("/api/calendar/events"))
        _record(
            seen,
            "calendar_decide_unknown",
            client.post("/api/calendar/approvals/task-nope/decision", json={"decision": "approve"}),
        )
        _record(seen, "mail_unbind", client.delete("/api/mail/account"))
    return seen


def test_http_contract_matches_snapshot(tmp_path, update_contract):
    actual = _collect(tmp_path / "contract.sqlite3")

    if update_contract:
        write_contract_snapshot(SNAPSHOT, actual)
        pytest.skip(f"已重新生成契约快照：{SNAPSHOT}")

    if not SNAPSHOT.exists():
        pytest.fail(f"缺少契约快照，请先生成：{SNAPSHOT}")

    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    missing = sorted(set(expected) - set(actual))
    added = sorted(set(actual) - set(expected))
    changed = sorted(
        name for name in set(expected) & set(actual) if expected[name] != actual[name]
    )

    assert not missing, f"快照里有、实际没有的接口：{missing}"
    assert not added, f"实际有、快照里没有的接口：{added}"
    assert not changed, (
        "以下接口的返回结构发生变化，若是预期改动请用 "
        f"`pytest tests/test_api_contract.py --update-contract` 更新快照：{changed}"
    )


def test_committed_openapi_matches_current_app():
    """前端类型来自提交在仓库里的 openapi.json，它必须与当前后端一致。"""

    from app.main import create_app

    committed = Path(__file__).parents[1] / "frontend" / "openapi.json"
    assert committed.exists(), (
        "缺少 frontend/openapi.json，请运行 "
        "`uv run python scripts/export_openapi.py` 后执行 `npm run types:gen`"
    )

    current = json.loads(json.dumps(create_app().openapi(), ensure_ascii=False, sort_keys=True))
    stored = json.loads(committed.read_text(encoding="utf-8"))

    assert current == stored, (
        "frontend/openapi.json 与当前后端 schema 不一致。请依次执行：\n"
        "  uv run python scripts/export_openapi.py\n"
        "  cd frontend && npm run types:gen"
    )
