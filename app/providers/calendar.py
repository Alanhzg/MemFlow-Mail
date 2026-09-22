"""统一日历接口与本地模拟实现。Calendar provider contract and local mock."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any, Protocol
from uuid import uuid4


class CalendarProviderError(RuntimeError):
    """可安全展示给用户的日历 Provider 错误。"""


class CalendarProvider(Protocol):
    """阶段4统一日历接口；写操作必须由上层 HITL 批准后调用。"""

    provider_name: str

    def list_events(self, start: str | None, end: str | None) -> list[dict[str, Any]]: ...
    def find_free_slots(
        self, start: str, end: str, duration_minutes: int
    ) -> list[dict[str, str]]: ...
    def create_event(self, event: dict[str, Any]) -> dict[str, Any]: ...
    def update_event(self, event_id: str, event: dict[str, Any]) -> dict[str, Any]: ...
    def delete_event(self, event_id: str) -> dict[str, Any]: ...


class MockCalendarProvider:
    """在内存中执行日历操作，供阶段4本地开发和可重复测试使用。"""

    provider_name = "mock-calendar"

    def __init__(self, initial_events: list[dict[str, Any]] | None = None) -> None:
        self._events = {
            item["event_id"]: deepcopy(item) for item in (initial_events or [])
        }

    def list_events(
        self, start: str | None = None, end: str | None = None
    ) -> list[dict[str, Any]]:
        events = list(self._events.values())
        if start:
            events = [item for item in events if item["end_at"] >= start]
        if end:
            events = [item for item in events if item["start_at"] <= end]
        return sorted((deepcopy(item) for item in events), key=lambda item: item["start_at"])

    def find_free_slots(
        self, start: str, end: str, duration_minutes: int
    ) -> list[dict[str, str]]:
        cursor = datetime.fromisoformat(start)
        boundary = datetime.fromisoformat(end)
        busy = self.list_events(start, end)
        slots: list[dict[str, str]] = []
        for event in busy:
            event_start = datetime.fromisoformat(event["start_at"])
            if event_start - cursor >= timedelta(minutes=duration_minutes):
                slots.append(
                    {
                        "start_at": cursor.isoformat(),
                        "end_at": (cursor + timedelta(minutes=duration_minutes)).isoformat(),
                    }
                )
            cursor = max(cursor, datetime.fromisoformat(event["end_at"]))
        if boundary - cursor >= timedelta(minutes=duration_minutes):
            slots.append(
                {
                    "start_at": cursor.isoformat(),
                    "end_at": (cursor + timedelta(minutes=duration_minutes)).isoformat(),
                }
            )
        return slots

    def create_event(self, event: dict[str, Any]) -> dict[str, Any]:
        event_id = event.get("event_id") or f"event-{uuid4().hex}"
        stored = {"event_id": event_id, "provider": self.provider_name, **deepcopy(event)}
        self._events[event_id] = stored
        return deepcopy(stored)

    def update_event(self, event_id: str, event: dict[str, Any]) -> dict[str, Any]:
        if event_id not in self._events:
            raise CalendarProviderError(f"未找到日程：{event_id}")
        stored = {
            **self._events[event_id],
            **deepcopy(event),
            "event_id": event_id,
            "provider": self.provider_name,
        }
        self._events[event_id] = stored
        return deepcopy(stored)

    def delete_event(self, event_id: str) -> dict[str, Any]:
        if event_id not in self._events:
            raise CalendarProviderError(f"未找到日程：{event_id}")
        deleted = self._events.pop(event_id)
        return {"event_id": event_id, "deleted": True, "title": deleted["title"]}
