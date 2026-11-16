"""中文日期时间解析的共享规则。Shared Chinese date/time parsing rules."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.chinese_datetime import (
    apply_day_period,
    base_datetime,
    find_date_text,
    local_timezone,
    parse_date,
    parse_datetime_in_text,
)
from app.tasks import extract_email_tasks

# 2026-09-30 是周三，方便覆盖「本周」「下周」「不带前缀」三种语义。
WEDNESDAY = datetime(2026, 9, 30, 9, 0, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("今天", date(2026, 9, 30)),
        ("明天", date(2026, 10, 1)),
        ("后天", date(2026, 10, 2)),
        ("周三", date(2026, 9, 30)),
        ("本周三", date(2026, 9, 30)),
        ("下周三", date(2026, 10, 7)),
        ("周五", date(2026, 10, 2)),
        ("本周五", date(2026, 10, 2)),
        ("下周一", date(2026, 10, 5)),
        ("星期日", date(2026, 10, 4)),
        ("10月8日", date(2026, 10, 8)),
        ("2026年12月3日", date(2026, 12, 3)),
    ],
)
def test_parse_date_handles_relative_and_absolute_forms(text, expected):
    assert parse_date(text, WEDNESDAY) == expected


def test_next_week_prefix_is_not_silently_dropped():
    """「下周三」曾被截断成「周三」并算成本周，这里锁住修复。"""

    assert parse_date("下周三", WEDNESDAY) == date(2026, 10, 7)
    assert parse_date("周三", WEDNESDAY) == date(2026, 9, 30)
    assert parse_date("下周三", WEDNESDAY) != parse_date("周三", WEDNESDAY)


def test_absolute_date_without_year_rolls_to_next_year():
    """没写年份且日期已过去时视为明年，不返回过去的日期。"""

    assert parse_date("1月5日", WEDNESDAY) == date(2027, 1, 5)


@pytest.mark.parametrize("text", ["", None, "项目进度", "尽快", "2月30日"])
def test_parse_date_returns_none_for_unsupported_input(text):
    assert parse_date(text, WEDNESDAY) is None


@pytest.mark.parametrize(
    ("period", "hour", "minute", "expected_hour"),
    [
        ("下午", 3, 0, 15),
        ("晚上", 8, 30, 20),
        ("上午", 9, 0, 9),
        ("上午", 12, 0, 0),
        ("", 14, 0, 14),
    ],
)
def test_apply_day_period_converts_to_24_hour_clock(period, hour, minute, expected_hour):
    result = apply_day_period(date(2026, 9, 25), hour, minute, period)

    assert result is not None
    assert (result.hour, result.minute) == (expected_hour, minute)


def test_apply_day_period_rejects_invalid_time():
    assert apply_day_period(date(2026, 9, 25), 25, 0) is None


@pytest.mark.parametrize(
    ("text", "expected_start"),
    [
        ("请参加2026年9月25日下午3点的项目会议", "2026-09-25T15:00:00+08:00"),
        ("明天下午3点开会", "2026-10-01T15:00:00+08:00"),
        ("后天上午9点开会", "2026-10-02T09:00:00+08:00"),
        ("下周三上午10点开会", "2026-10-07T10:00:00+08:00"),
        ("周五 14:30 面试", "2026-10-02T14:30:00+08:00"),
        ("10月8日晚上8点答辩", "2026-10-08T20:00:00+08:00"),
    ],
)
def test_parse_datetime_in_text_supports_all_date_forms(text, expected_start):
    result = parse_datetime_in_text(text, WEDNESDAY)

    assert result is not None
    assert result.isoformat() == expected_start


@pytest.mark.parametrize(
    "text",
    ["我们之后找时间讨论项目", "找时间开会", "下午三点聊一下"],
)
def test_parse_datetime_in_text_requires_explicit_date(text):
    assert parse_datetime_in_text(text, WEDNESDAY) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # 「本周」后跟的不是星期几，不能当日期，与待办提取的既有行为一致
        ("请回复本周项目进度", None),
        ("请回复本周三的项目进度", "本周三"),
        ("确认周五前能否提交", "周五前"),
        ("请在10月8日前提交报告", "10月8日前"),
        ("明天要交", "明天"),
        ("系统构建已经完成", None),
    ],
)
def test_find_date_text_returns_original_wording(text, expected):
    assert find_date_text(text) == expected


def test_tasks_and_calendar_share_the_same_weekday_semantics():
    """待办与日程必须对「下周三」给出一致结果，这是两套解析合并的目的。"""

    tasks = extract_email_tasks(
        {"body": "请在下周三前提交报告，并参加下周三上午10点的评审会。"},
        now=WEDNESDAY,
    )
    due = next(task for task in tasks if task["due_at"])
    meeting = parse_datetime_in_text("下周三上午10点评审会", WEDNESDAY)

    assert due["due_at"] == "2026-10-07"
    assert meeting is not None and meeting.date() == date(2026, 10, 7)


def test_base_datetime_prefers_explicit_now_then_received_at():
    explicit = base_datetime({}, now=WEDNESDAY)
    from_email = base_datetime({"received_at": "2026-09-25T10:00:00+08:00"})
    fallback = base_datetime({})

    assert explicit == WEDNESDAY
    assert from_email.date() == date(2026, 9, 25)
    # 没有显式时间和收件时间时退回当前时刻，但必须是带时区的
    assert fallback.tzinfo is not None


def test_local_timezone_is_configurable(monkeypatch):
    monkeypatch.setenv("MEMFLOW_TIMEZONE", "UTC")
    local_timezone.cache_clear()

    try:
        assert str(local_timezone()) == "UTC"
    finally:
        monkeypatch.delenv("MEMFLOW_TIMEZONE")
        local_timezone.cache_clear()
