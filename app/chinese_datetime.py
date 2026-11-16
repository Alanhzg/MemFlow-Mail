"""中文日期时间解析。Chinese date and time parsing.

待办截止日期（``app/tasks.py``）和日程建议（``app/nodes.py``）此前各写一套
正则，规则并不一致：只有前者支持「本周/下周」，只有后者支持「今天」，
而且两边对「没有写年份且日期已过去」的处理也不同。这个模块把日期词表、
时区基准和时段换算集中到一处，两边只保留各自的扫描方式。
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "Asia/Shanghai"

# 「日」和「天」都表示周日，统一映射到同一个下标。
WEEKDAY_CHARS = "一二三四五六日天"
RELATIVE_DAYS = {"今天": 0, "明天": 1, "后天": 2}
DAY_PERIODS = ("上午", "下午", "晚上")

_DATE_SUFFIX = r"(?:之前|以前|前)?"
_ABSOLUTE_DATE = re.compile(rf"(?:(20\d{{2}})[年\-/])?(\d{{1,2}})[月\-/](\d{{1,2}})日{_DATE_SUFFIX}")
# 前缀只取「本」或「下」：写成 (本周|下周) 时，紧跟的 周|星期 就无法匹配，
# 「下周三」会被静默截断成「周三」，于是被算成本周。
_WEEKDAY_DATE = re.compile(rf"(本|下)?(?:周|星期)([一二三四五六日天]){_DATE_SUFFIX}")
_RELATIVE_DATE = re.compile(rf"(今天|明天|后天){_DATE_SUFFIX}")

_CLOCK = r"(上午|下午|晚上)?\s*(\d{1,2})(?::|点)(\d{1,2})?"
_DATETIME_CANDIDATES = (
    re.compile(rf"(?:(20\d{{2}})[年\-/])?(\d{{1,2}})[月\-/](\d{{1,2}})日?[^\d]{{0,12}}?{_CLOCK}"),
    re.compile(rf"(今天|明天|后天)[^\d]{{0,12}}?{_CLOCK}"),
    re.compile(rf"(本|下)?(?:周|星期)([一二三四五六日天])[^\d]{{0,12}}?{_CLOCK}"),
)


@lru_cache(maxsize=8)
def local_timezone(name: str | None = None) -> ZoneInfo:
    """返回本地时区；未指定时读取 ``MEMFLOW_TIMEZONE`` 配置。"""

    if name is None:
        from app.settings import Settings

        name = Settings().timezone
    return ZoneInfo(name)


def base_datetime(email: dict[str, Any], *, now: datetime | None = None) -> datetime:
    """计算解析相对日期时的参照时刻。

    优先使用显式传入的 ``now``，其次是邮件收件时间，最后退回当前时刻。
    """

    timezone = local_timezone()
    if now is not None:
        return now.astimezone(timezone) if now.tzinfo else now.replace(tzinfo=timezone)
    received_at = email.get("received_at")
    if received_at:
        try:
            parsed = datetime.fromisoformat(str(received_at).replace("Z", "+00:00"))
            return parsed.astimezone(timezone)
        except ValueError:
            pass
    return datetime.now(timezone)


def parse_date(value: str | None, base: datetime) -> date | None:
    """解析单个日期表达：``10月8日``、``明天``、``下周三``。

    没写年份的绝对日期如果已经过去，视为下一年，避免把「10月8日」理解成
    去年；相对星期没有前缀时取最近一次，与原先待办解析保持一致。
    """

    if not value:
        return None
    normalized = re.sub(r"(?:之前|以前|前)$", "", value.strip())
    if not normalized:
        return None

    absolute = _ABSOLUTE_DATE.fullmatch(normalized)
    if absolute:
        year_text, month, day = absolute.groups()
        year = int(year_text or base.year)
        try:
            result = date(year, int(month), int(day))
        except ValueError:
            return None
        if year_text is None and result < base.date():
            try:
                result = result.replace(year=year + 1)
            except ValueError:
                return None
        return result

    relative = _RELATIVE_DATE.fullmatch(normalized)
    if relative:
        return (base + timedelta(days=RELATIVE_DAYS[relative.group(1)])).date()

    weekday = _WEEKDAY_DATE.fullmatch(normalized)
    if weekday:
        prefix, char = weekday.groups()
        target = WEEKDAY_CHARS.index(char)
        if target == 7:
            target = 6
        if prefix == "下":
            delta = 7 - base.weekday() + target
        else:
            # 「本周X」与不带前缀的「周X」都取最近一次：今天就是当天时取当天。
            delta = target - base.weekday()
            if delta < 0:
                delta += 7
        return (base + timedelta(days=delta)).date()

    return None


def apply_day_period(
    moment: date, hour: int, minute: int = 0, period: str = ""
) -> datetime | None:
    """把表示时间段的词换算成 24 小时制；越界时间返回 ``None``。"""

    if period in {"下午", "晚上"} and hour < 12:
        hour += 12
    elif period == "上午" and hour == 12:
        hour = 0
    try:
        return datetime(
            moment.year, moment.month, moment.day, hour, minute, tzinfo=local_timezone()
        )
    except ValueError:
        return None


def parse_datetime_in_text(text: str, base: datetime) -> datetime | None:
    """从连续文本中找出第一个「日期 + 时间」表达。

    依次尝试绝对日期、相对日和相对星期三种写法，取最先命中的一种。
    """

    for index, pattern in enumerate(_DATETIME_CANDIDATES):
        match = pattern.search(text)
        if match is None:
            continue
        if index == 0:
            year, month, day, period, hour, minute = match.groups()
            token = f"{year}年{month}月{day}日" if year else f"{month}月{day}日"
        elif index == 1:
            token, period, hour, minute = match.groups()
        else:
            prefix, char, period, hour, minute = match.groups()
            token = f"{prefix or ''}{'周'}{char}"
        parsed = parse_date(token, base)
        if parsed is None:
            continue
        return apply_day_period(parsed, int(hour), int(minute or 0), period or "")
    return None


def find_date_text(text: str) -> str | None:
    """找出文本中出现的第一个日期词，保持原文写法。"""

    for pattern in (_ABSOLUTE_DATE, _WEEKDAY_DATE, _RELATIVE_DATE):
        match = pattern.search(text)
        if match is not None:
            return match.group(0)
    return None
