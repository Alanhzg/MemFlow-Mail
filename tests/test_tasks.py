from datetime import datetime
from zoneinfo import ZoneInfo

from app.tasks import extract_email_tasks


def test_extracts_explicit_tasks_and_normalizes_weekday_deadline():
    tasks = extract_email_tasks(
        {
            "body": "请回复本周项目进度，并确认周五前能否提交演示版本。",
        },
        now=datetime(2026, 9, 30, 9, 0, tzinfo=ZoneInfo("Asia/Shanghai")),
    )

    assert [task["title"] for task in tasks] == [
        "回复本周项目进度",
        "确认周五前能否提交演示版本",
    ]
    assert tasks[0]["due_at"] is None
    assert tasks[1]["due_text"] == "周五前"
    assert tasks[1]["due_at"] == "2026-10-02"


def test_does_not_turn_negative_or_informational_text_into_tasks():
    assert extract_email_tasks({"body": "系统构建已经完成，无需回复。"}) == []
    assert extract_email_tasks({"body": "项目进度已更新，周五发布。"}) == []


def test_extracts_absolute_deadline_without_inventing_time():
    tasks = extract_email_tasks(
        {"body": "请在10月8日前提交测试报告。", "received_at": "2026-09-30T09:00:00+08:00"}
    )

    assert tasks[0]["due_text"] == "10月8日前"
    assert tasks[0]["due_at"] == "2026-10-08"
