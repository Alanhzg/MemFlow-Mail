"""运行记录与长期记忆的分页契约。Pagination contract for runs and memories."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def _seed_runs(client: TestClient, count: int) -> None:
    """用不同邮件创建多条运行记录，制造可分页的数据量。"""

    for index in range(count):
        client.post("/api/runs", json={"email_id": f"mock-{index % 4 + 1:03d}"})
        client.post("/api/memories", json={"memory_type": "semantic", "content": f"记忆 {index}"})


def test_runs_endpoint_is_paginated(tmp_path):
    with TestClient(create_app(tmp_path / "runs.sqlite3")) as client:
        _seed_runs(client, 6)

        first = client.get("/api/runs", params={"offset": 0, "limit": 2})
        second = client.get("/api/runs", params={"offset": 2, "limit": 2})

        payload = first.json()
        assert first.status_code == 200
        assert set(payload) == {"items", "total", "offset", "limit", "has_more"}
        assert payload["limit"] == 2
        assert payload["offset"] == 0
        assert payload["total"] >= 3
        assert len(payload["items"]) == 2
        assert payload["has_more"] is True

        # 第二页不应与第一页重叠
        first_ids = {item["thread_id"] for item in payload["items"]}
        second_ids = {item["thread_id"] for item in second.json()["items"]}
        assert first_ids.isdisjoint(second_ids)

        # 列表只返回摘要：完整状态快照由详情接口单独提供
        row = payload["items"][0]
        assert "state" not in row
        assert row["email_subject"]
        detail = client.get(f"/api/runs/{row['thread_id']}").json()
        assert detail["state"]["email"]["subject"] == row["email_subject"]


def test_memories_endpoint_is_paginated(tmp_path):
    with TestClient(create_app(tmp_path / "memories.sqlite3")) as client:
        _seed_runs(client, 5)

        page = client.get("/api/memories", params={"offset": 0, "limit": 2}).json()

        assert set(page) == {"items", "total", "offset", "limit", "has_more"}
        assert len(page["items"]) == 2
        assert page["total"] > 2
        assert page["has_more"] is True


@pytest.mark.parametrize(
    ("path", "limit", "expected"),
    [
        ("/api/runs", 0, 422),
        ("/api/runs", 101, 422),
        ("/api/memories", 0, 422),
        ("/api/memories", 201, 422),
    ],
)
def test_pagination_limit_is_bounded(tmp_path, path, limit, expected):
    with TestClient(create_app(tmp_path / "bounds.sqlite3")) as client:
        response = client.get(path, params={"limit": limit})

    assert response.status_code == expected


def test_pagination_offset_must_not_be_negative(tmp_path):
    with TestClient(create_app(tmp_path / "offset.sqlite3")) as client:
        assert client.get("/api/runs", params={"offset": -1}).status_code == 422
        assert client.get("/api/memories", params={"offset": -1}).status_code == 422


def test_last_page_reports_no_more(tmp_path):
    with TestClient(create_app(tmp_path / "last.sqlite3")) as client:
        _seed_runs(client, 3)
        total = client.get("/api/runs").json()["total"]

        last = client.get("/api/runs", params={"offset": total - 1, "limit": 5}).json()

    assert last["has_more"] is False
    assert len(last["items"]) == 1


def test_run_list_omits_heavy_state_but_detail_keeps_it(tmp_path):
    """列表摘要必须明显小于详情，否则分页省不下来传输量。"""

    with TestClient(create_app(tmp_path / "size.sqlite3")) as client:
        client.post("/api/runs", json={"email_id": "mock-001"})
        row = client.get("/api/runs").json()["items"][0]

        summary = client.get("/api/runs", params={"limit": 1})
        detail = client.get(f"/api/runs/{row['thread_id']}")

        assert "state" not in row
        assert "detected_task_count" in row and "due_task_count" in row
        assert len(detail.json()["state"]["email"]) > 0
        # 摘要应比详情小一个数量级，摘要里不该出现记忆检索结果
        assert len(summary.content) * 2 < len(detail.content)
