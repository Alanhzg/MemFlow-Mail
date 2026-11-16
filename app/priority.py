"""根据风险、截止日期和已确认记忆计算可解释的邮件优先级。"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.chinese_datetime import local_timezone


_RANKS = {"low": 0, "normal": 1, "high": 2, "urgent": 3}


def _raise_priority(current: str, candidate: str) -> str:
    return candidate if _RANKS[candidate] > _RANKS[current] else current


def assess_email_priority(
    state: dict[str, Any], *, today: date | None = None
) -> dict[str, Any]:
    """优先级只能被证据提升；每个提升因素都返回可展示的理由。"""

    classification = str(state.get("classification", ""))
    priority = "low" if classification in {"IGNORE", "NOTIFY"} else "normal"
    reasons: list[dict[str, Any]] = []

    if classification in {"IGNORE", "NOTIFY"}:
        reasons.append({"code": "NO_REPLY_REQUIRED", "label": "邮件无需回复"})
    if state.get("risk_level") == "high":
        priority = _raise_priority(priority, "high")
        reasons.append({"code": "HIGH_RISK_REVIEW", "label": "高风险邮件需要尽快人工检查"})

    email = state.get("email", {})
    text = f"{email.get('subject', '')} {email.get('body', '')}"
    if re.search(r"(?:紧急|立即|马上|尽快|火急|urgent|asap|immediately)", text, re.IGNORECASE):
        priority = "urgent"
        reasons.append({"code": "URGENT_LANGUAGE", "label": "来信包含明确紧急表达"})

    local_today = today or datetime.now(local_timezone()).date()
    due_dates: list[date] = []
    for task in state.get("detected_tasks", []):
        try:
            if task.get("due_at"):
                due_dates.append(date.fromisoformat(str(task["due_at"])))
        except ValueError:
            continue
    if due_dates:
        days_left = (min(due_dates) - local_today).days
        if days_left <= 0:
            priority = "urgent"
            reasons.append({"code": "DUE_TODAY_OR_OVERDUE", "label": "待办已到期或今天到期"})
        elif days_left <= 3:
            priority = _raise_priority(priority, "high")
            reasons.append({"code": "DUE_SOON", "label": f"最近截止日期还有 {days_left} 天"})

    for memory in state.get("retrieved_memories", []):
        if memory.get("evidence_group") not in {"relevant", "general_preference"}:
            continue
        content = str(memory.get("content", ""))
        target = None
        if re.search(r"(?:视为紧急|最高优先|紧急处理|立即优先)", content):
            target = "urgent"
        elif re.search(r"(?:优先处理|重要邮件|提高优先级)", content):
            target = "high"
        if target and _RANKS[target] > _RANKS[priority]:
            priority = target
            reasons.append(
                {
                    "code": "MEMORY_PRIORITY_BOOST",
                    "label": "已确认记忆要求提高此类邮件的优先级",
                    "source_memory_id": memory.get("memory_id"),
                }
            )

    if not reasons:
        reasons.append({"code": "STANDARD_REPLY", "label": "普通回复请求，没有紧急信号"})
    return {"priority": priority, "priority_reasons": reasons}
