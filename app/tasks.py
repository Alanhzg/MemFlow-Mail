"""从邮件明确请求中提取可审计的待办与截止日期。"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.chinese_datetime import base_datetime, find_date_text, parse_date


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


def extract_email_tasks(
    email: dict[str, Any], *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """只提取邮件中明确提出的行动请求，不根据主题臆测任务。"""

    body = str(email.get("body", ""))
    base = base_datetime(email, now=now)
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
            due_text = find_date_text(title)
            due_at = parse_date(due_text, base)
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
