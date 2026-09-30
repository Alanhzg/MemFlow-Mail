"""从邮件明确请求中提取可审计的待办与截止日期。"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo


_REQUEST_MARKERS = re.compile(
    r"(?:请(?:你|您)?|麻烦(?:你|您)?|需要(?:你|您)?|务必|请于|please|could you|can you|need you to)",
    re.IGNORECASE,
)
_NEGATIVE_MARKERS = re.compile(
    r"(?:无需|无须|不用|不必|请勿|勿|不要|不需要).{0,8}(?:回复|处理|操作|提交|确认)",
    re.IGNORECASE,
)
_ACTION_WORDS = re.compile(
    r"(?:回复|确认|提交|提供|发送|完成|检查|准备|更新|安排|参加|填写|签署|反馈|处理|转账|付款|"
    r"reply|confirm|submit|provide|send|complete|review|prepare|update|attend|sign|pay)",
    re.IGNORECASE,
)
_DUE_PATTERNS = (
    re.compile(r"(?:(?:20\d{2})年)?\d{1,2}月\d{1,2}日(?:之前|以前|前)?"),
    re.compile(r"(?:本周|下周)?(?:周|星期)[一二三四五六日天](?:之前|以前|前)?"),
    re.compile(r"(?:今天|明天|后天)(?:之前|以前|前)?"),
)


def _base_datetime(email: dict[str, Any], now: datetime | None) -> datetime:
    timezone = ZoneInfo("Asia/Shanghai")
    if now is not None:
        return now.astimezone(timezone) if now.tzinfo else now.replace(tzinfo=timezone)
    received_at = email.get("received_at")
    try:
        if received_at:
            return datetime.fromisoformat(str(received_at).replace("Z", "+00:00")).astimezone(
                timezone
            )
    except ValueError:
        pass
    return datetime.now(timezone)


def _due_text(text: str) -> str | None:
    for pattern in _DUE_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def _due_date(value: str | None, base: datetime) -> date | None:
    if not value:
        return None
    normalized = re.sub(r"(?:之前|以前|前)$", "", value)
    absolute = re.fullmatch(r"(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日", normalized)
    if absolute:
        year = int(absolute.group(1) or base.year)
        try:
            result = date(year, int(absolute.group(2)), int(absolute.group(3)))
        except ValueError:
            return None
        if absolute.group(1) is None and result < base.date():
            result = result.replace(year=year + 1)
        return result
    relative_days = {"今天": 0, "明天": 1, "后天": 2}
    if normalized in relative_days:
        return (base + timedelta(days=relative_days[normalized])).date()
    weekday = re.fullmatch(r"(本周|下周)?(?:周|星期)([一二三四五六日天])", normalized)
    if weekday:
        target = "一二三四五六日天".index(weekday.group(2))
        if target == 7:
            target = 6
        if weekday.group(1) == "下周":
            delta = 7 - base.weekday() + target
        else:
            delta = target - base.weekday()
            if delta < 0:
                delta += 7
        return (base + timedelta(days=delta)).date()
    return None


def extract_email_tasks(
    email: dict[str, Any], *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """只提取邮件中明确提出的行动请求，不根据主题臆测任务。"""

    body = str(email.get("body", ""))
    base = _base_datetime(email, now)
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sentence in re.split(r"[。！？!?；;\n]+", body):
        sentence = sentence.strip()
        if not sentence or not _REQUEST_MARKERS.search(sentence) or _NEGATIVE_MARKERS.search(sentence):
            continue
        for clause in re.split(r"[，,]|(?:并且|以及|并)", sentence):
            title = _REQUEST_MARKERS.sub("", clause, count=1).strip(" ：:、,，")
            title = re.sub(r"^(?:并且|以及|并)", "", title).strip()
            if not title or _NEGATIVE_MARKERS.search(title) or not _ACTION_WORDS.search(title):
                continue
            title = title[:160]
            key = re.sub(r"\s+", "", title).lower()
            if key in seen:
                continue
            seen.add(key)
            due_text = _due_text(title)
            due_at = _due_date(due_text, base)
            tasks.append(
                {
                    "task_id": f"email-task-{len(tasks) + 1}",
                    "title": title,
                    "due_text": due_text,
                    "due_at": due_at.isoformat() if due_at else None,
                    "source": "email_explicit_request",
                    "status": "open",
                }
            )
    return tasks
