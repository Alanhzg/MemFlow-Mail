"""阶段4日程建议和 HITL 日历测试。Stage 4 calendar and HITL tests."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.mock_data import initial_state
from app.nodes import suggest_calendar
from app.providers import MockCalendarProvider, MockMailProvider
from app.service import MailWorkflowService


def _event() -> dict:
    return {
        "title": "项目周会",
        "start_at": "2026-09-25T15:00:00+08:00",
        "end_at": "2026-09-25T16:00:00+08:00",
        "timezone": "Asia/Shanghai",
        "attendees": ["teacher@example.com"],
        "description": "讨论项目进度",
    }


def test_calendar_node_extracts_explicit_chinese_datetime():
    state = initial_state(
        {
            "message_id": "calendar-mail",
            "from": "teacher@example.com",
            "subject": "项目会议",
            "body": "请参加2026年9月25日下午3点的项目会议，预计2小时。",
        },
        thread_id="calendar-node",
    )

    result = suggest_calendar(state)
    event = result["calendar_suggestion"]["event"]

    assert result["trace_events"][0]["detected"] is True
    assert event["start_at"] == "2026-09-25T15:00:00+08:00"
    assert event["end_at"] == "2026-09-25T17:00:00+08:00"
    assert event["attendees"] == ["teacher@example.com"]


def test_calendar_node_requires_explicit_date_and_time():
    state = initial_state(
        {
            "message_id": "calendar-no-time",
            "from": "teacher@example.com",
            "subject": "找时间开会",
            "body": "我们之后找时间讨论项目。",
        },
        thread_id="calendar-no-time",
    )

    result = suggest_calendar(state)

    assert result["calendar_suggestion"] == {}
    assert result["trace_events"][0]["detected"] is False


def test_mock_calendar_provider_crud_and_free_slots():
    provider = MockCalendarProvider()
    created = provider.create_event(_event())
    updated = provider.update_event(created["event_id"], {**_event(), "title": "新周会"})
    slots = provider.find_free_slots(
        "2026-09-25T14:00:00+08:00",
        "2026-09-25T18:00:00+08:00",
        60,
    )

    assert updated["title"] == "新周会"
    assert len(provider.list_events(None, None)) == 1
    assert slots == [
        {
            "start_at": "2026-09-25T14:00:00+08:00",
            "end_at": "2026-09-25T15:00:00+08:00",
        },
        {
            "start_at": "2026-09-25T16:00:00+08:00",
            "end_at": "2026-09-25T17:00:00+08:00",
        },
    ]
    assert provider.delete_event(created["event_id"])["deleted"] is True


def test_calendar_write_requires_approval_and_persists_event(tmp_path):
    db_path = tmp_path / "calendar.sqlite3"
    with TestClient(create_app(db_path)) as client:
        proposal = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": _event()},
        )
        before = client.get("/api/calendar/events")
        pending = client.get("/api/calendar/approvals")

        assert proposal.status_code == 201
        assert before.json() == []
        assert len(pending.json()) == 1

        task_id = proposal.json()["task_id"]
        approved = client.post(
            f"/api/calendar/approvals/{task_id}/decision",
            json={"decision": "approve", "event": _event()},
        )
        after = client.get("/api/calendar/events")

    assert approved.status_code == 200
    assert approved.json()["status"] == "created"
    assert len(after.json()) == 1
    assert after.json()[0]["title"] == "项目周会"
    with TestClient(create_app(db_path)) as restarted:
        assert restarted.get("/api/calendar/events").json()[0]["title"] == "项目周会"


def test_calendar_free_slots_api_is_read_only(tmp_path):
    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        response = client.get(
            "/api/calendar/free-slots",
            params={
                "start": "2026-09-25T14:00:00+08:00",
                "end": "2026-09-25T18:00:00+08:00",
                "duration_minutes": 60,
            },
        )

    assert response.status_code == 200
    assert response.json()[0]["start_at"] == "2026-09-25T14:00:00+08:00"


@pytest.mark.parametrize(
    ("duration_minutes", "expected_status"),
    [(15, 200), (480, 200), (14, 422), (481, 422)],
)
def test_calendar_free_slots_duration_boundaries(
    tmp_path, duration_minutes, expected_status
):
    with TestClient(create_app(tmp_path / f"calendar-{duration_minutes}.sqlite3")) as client:
        response = client.get(
            "/api/calendar/free-slots",
            params={
                "start": "2026-09-25T08:00:00+08:00",
                "end": "2026-09-26T08:00:00+08:00",
                "duration_minutes": duration_minutes,
            },
        )

    assert response.status_code == expected_status


def test_calendar_update_requires_approval(tmp_path):
    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        create_task = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": _event()},
        ).json()
        client.post(
            f"/api/calendar/approvals/{create_task['task_id']}/decision",
            json={"decision": "approve"},
        )
        event = client.get("/api/calendar/events").json()[0]
        changed = {**_event(), "title": "项目复盘会"}

        update_task = client.post(
            "/api/calendar/proposals",
            json={
                "action": "update",
                "event_id": event["event_id"],
                "event": changed,
            },
        ).json()
        assert client.get("/api/calendar/events").json()[0]["title"] == "项目周会"

        client.post(
            f"/api/calendar/approvals/{update_task['task_id']}/decision",
            json={"decision": "approve", "event": changed},
        )
        updated = client.get("/api/calendar/events").json()[0]

    assert updated["title"] == "项目复盘会"


def test_overlapping_calendar_event_is_blocked_but_adjacent_event_is_allowed(tmp_path):
    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        first_task = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": _event()},
        ).json()
        client.post(
            f"/api/calendar/approvals/{first_task['task_id']}/decision",
            json={"decision": "approve"},
        )

        overlapping = {
            **_event(),
            "title": "重叠会议",
            "start_at": "2026-09-25T15:30:00+08:00",
            "end_at": "2026-09-25T16:30:00+08:00",
        }
        conflict_task = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": overlapping},
        ).json()
        conflict = client.post(
            f"/api/calendar/approvals/{conflict_task['task_id']}/decision",
            json={"decision": "approve"},
        )

        adjacent = {
            **_event(),
            "title": "后续会议",
            "start_at": "2026-09-25T16:00:00+08:00",
            "end_at": "2026-09-25T17:00:00+08:00",
        }
        adjacent_task = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": adjacent},
        ).json()
        allowed = client.post(
            f"/api/calendar/approvals/{adjacent_task['task_id']}/decision",
            json={"decision": "approve"},
        )

    assert conflict.status_code == 409
    assert "项目周会" in conflict.json()["detail"]
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "created"


def test_calendar_delete_also_requires_approval(tmp_path):
    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        create_task = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": _event()},
        ).json()
        client.post(
            f"/api/calendar/approvals/{create_task['task_id']}/decision",
            json={"decision": "approve"},
        )
        event = client.get("/api/calendar/events").json()[0]

        delete_task = client.post(
            "/api/calendar/proposals",
            json={"action": "delete", "event_id": event["event_id"]},
        ).json()
        assert len(client.get("/api/calendar/events").json()) == 1

        deleted = client.post(
            f"/api/calendar/approvals/{delete_task['task_id']}/decision",
            json={"decision": "approve"},
        )

    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"


def test_calendar_event_validation_rejects_reverse_time(tmp_path):
    invalid = {**_event(), "end_at": "2026-09-25T14:00:00+08:00"}
    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        response = client.post(
            "/api/calendar/proposals",
            json={"action": "create", "event": invalid},
        )

    assert response.status_code == 422
    assert datetime.fromisoformat(invalid["end_at"]) < datetime.fromisoformat(
        invalid["start_at"]
    )


def test_email_calendar_suggestion_becomes_pending_calendar_approval(tmp_path):
    class CalendarMailProvider(MockMailProvider):
        def get_message(self, external_id: str) -> dict:
            if external_id == "calendar-mail":
                return {
                    "message_id": external_id,
                    "account_id": self.account_id,
                    "from": "teacher@example.com",
                    "subject": "项目会议邀请",
                    "body": "请参加2026年9月25日下午3点的项目会议，预计1小时。",
                }
            return super().get_message(external_id)

    with MailWorkflowService(
        tmp_path / "calendar.sqlite3", provider=CalendarMailProvider()
    ) as service:
        result = service.start("calendar-mail", thread_id="calendar-from-email")
        pending = service.list_calendar_approvals()

    assert result["calendar_suggestion"]["event"]["start_at"].endswith("15:00:00+08:00")
    assert len(pending) == 1
    assert pending[0]["source_thread_id"] == "calendar-from-email"
    assert pending[0]["action"] == "create"


def test_calendar_approval_conflict_releases_claim_for_retry(tmp_path):
    """冲突不算处理完成：退回待审批，用户调整时间后可以再次批准。"""

    with TestClient(create_app(tmp_path / "calendar.sqlite3")) as client:
        first_task = client.post(
            "/api/calendar/proposals", json={"action": "create", "event": _event()}
        ).json()
        client.post(f"/api/calendar/approvals/{first_task['task_id']}/decision", json={"decision": "approve"})

        overlapping = {**_event(), "title": "重叠会议", "start_at": "2026-09-25T15:30:00+08:00"}
        conflict_task = client.post(
            "/api/calendar/proposals", json={"action": "create", "event": overlapping}
        ).json()
        blocked = client.post(
            f"/api/calendar/approvals/{conflict_task['task_id']}/decision",
            json={"decision": "approve"},
        )
        still_pending = client.get("/api/calendar/approvals").json()

        adjusted = {**_event(), "title": "调整后会议", "start_at": "2026-09-26T10:00:00+08:00", "end_at": "2026-09-26T11:00:00+08:00"}
        retried = client.post(
            f"/api/calendar/approvals/{conflict_task['task_id']}/decision",
            json={"decision": "approve", "event": adjusted},
        )
        repeated = client.post(
            f"/api/calendar/approvals/{conflict_task['task_id']}/decision",
            json={"decision": "approve"},
        )

    assert blocked.status_code == 409
    assert [task["task_id"] for task in still_pending] == [conflict_task["task_id"]]
    assert retried.status_code == 200
    assert retried.json()["status"] == "created"
    assert repeated.status_code == 409


class _SlowCalendarProvider(MockCalendarProvider):
    """放慢写入，确保并发批准请求会真正重叠在一起。"""

    def create_event(self, event):
        time.sleep(0.25)
        return super().create_event(event)


def test_concurrent_calendar_approval_creates_one_event(tmp_path):
    provider = _SlowCalendarProvider()
    with MailWorkflowService(
        tmp_path / "calendar.sqlite3", calendar_provider=provider
    ) as service:
        task = service.propose_calendar_action(
            action="create", event_id=None, event=_event()
        )
        barrier = threading.Barrier(4)

        def approve(_: int) -> str:
            barrier.wait()
            try:
                service.decide_calendar_action(
                    task["task_id"], decision="approve", event=None, feedback=None
                )
                return "approved"
            except ValueError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(approve, range(4)))

        events = service.list_calendar_events()

    assert outcomes.count("approved") == 1
    assert len(events) == 1
