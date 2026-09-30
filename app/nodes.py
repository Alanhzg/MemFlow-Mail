"""阶段0节点与人工审批中断。Stage 0 nodes and the HITL interrupt."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from langgraph.types import interrupt

from app.mock_data import MOCK_MEMORIES
from app.mock_model import MockModel
from app.risk import has_high_risk_content
from app.providers.mail import MailProvider, MockMailProvider
from app.priority import assess_email_priority
from app.schemas import ApprovalDecision
from app.state import MailAgentState
from app.tasks import extract_email_tasks
from app.tool_registry import build_action_plan, validate_action_plan


def _event(node: str, **details: Any) -> list[dict[str, Any]]:
    """创建统一格式的节点轨迹事件。"""

    return [{"node": node, "status": "completed", **details}]


def parse_email(state: MailAgentState) -> dict[str, Any]:
    email = state.get("email", {})
    required = ("message_id", "from", "subject", "body")
    missing = [field for field in required if not email.get(field)]
    if missing:
        raise ValueError(f"Mock email is missing required fields: {', '.join(missing)}")
    normalized = dict(email)
    normalized["subject"] = str(email["subject"]).strip()
    normalized["body"] = str(email["body"]).strip()
    return {"email": normalized, "trace_events": _event("parse_email")}


def make_triage_email(model: MockModel):
    def triage_email(state: MailAgentState) -> dict[str, Any]:
        result = model.classify(state["email"])
        return {
            "classification": result.classification,
            "risk_level": result.risk_level,
            "trace_events": _event(
                "triage_email", classification=result.classification, reason=result.reason
            ),
        }

    return triage_email


def extract_tasks(state: MailAgentState) -> dict[str, Any]:
    tasks = extract_email_tasks(state["email"])
    return {
        "detected_tasks": tasks,
        "trace_events": _event(
            "extract_tasks",
            task_count=len(tasks),
            due_count=sum(1 for task in tasks if task.get("due_text")),
        ),
    }


def plan_actions(state: MailAgentState) -> dict[str, Any]:
    plan = build_action_plan(dict(state))
    validate_action_plan(plan)
    return {
        "plan": plan,
        "trace_events": _event(
            "plan_actions",
            goal=plan["goal"],
            tool_ids=[step["tool"] for step in plan["steps"]],
            step_count=len(plan["steps"]),
        ),
    }


def assess_priority(state: MailAgentState) -> dict[str, Any]:
    result = assess_email_priority(dict(state))
    return {
        **result,
        "trace_events": _event(
            "assess_priority",
            priority=result["priority"],
            reason_codes=[item["code"] for item in result["priority_reasons"]],
        ),
    }


def make_retrieve_memory(
    memory_reader: Callable[
        [str, str | None, dict[str, Any]], list[dict[str, Any]]
    ]
    | None = None,
):
    """创建可注入 SQLite 记忆读取器的检索节点。"""

    def retrieve_memory(state: MailAgentState) -> dict[str, Any]:
        memories = (
            memory_reader(
                state["user_id"], state.get("account_id"), dict(state["email"])
            )
            if memory_reader
            else [dict(item) for item in MOCK_MEMORIES]
        )
        return {
            "retrieved_memories": memories,
            "trace_events": _event(
                "retrieve_memory", memory_ids=[item["memory_id"] for item in memories]
            ),
        }

    return retrieve_memory


def apply_memory_rules(state: MailAgentState) -> dict[str, Any]:
    """消费受支持的程序规则；规则只允许提高风险，不能绕过模型安全底线。"""

    text = f"{state['email'].get('subject', '')} {state['email'].get('body', '')}".lower()
    sensitive_content = has_high_risk_content(
        str(state["email"].get("subject", "")),
        str(state["email"].get("body", "")),
    ) or "收款" in text
    applied = []
    for memory in state.get("retrieved_memories", []):
        rule_code = memory.get("structured_value", {}).get("rule_code")
        if (
            rule_code == "SENSITIVE_ACTION_REQUIRES_REVIEW"
            and sensitive_content
        ):
            applied.append(
                {
                    "memory_id": memory["memory_id"],
                    "rule_code": rule_code,
                    "content": memory["content"],
                }
            )

    elevated = bool(applied and state.get("classification") != "ESCALATE")
    events = _event(
        "apply_memory_rules",
        rule_codes=[item["rule_code"] for item in applied],
        elevated=elevated,
    )
    update: dict[str, Any] = {
        "applied_rules": applied,
        "trace_events": events,
    }
    if applied:
        update["classification"] = "ESCALATE"
        update["risk_level"] = "high"
    if elevated:
        revised_plan = build_action_plan(
            {**dict(state), "classification": "ESCALATE", "risk_level": "high"}
        )
        validate_action_plan(revised_plan)
        update["plan"] = revised_plan
        update["trace_events"] = events + _event(
            "revise_plan",
            reason="memory_rule_elevated_risk",
            tool_ids=[step["tool"] for step in revised_plan["steps"]],
            step_count=len(revised_plan["steps"]),
        )
    return update


def suggest_calendar(state: MailAgentState) -> dict[str, Any]:
    """从包含明确日期和时间的邮件中生成待审批日程建议。"""

    email = state["email"]
    text = f"{email.get('subject', '')} {email.get('body', '')}"
    intent_words = ("会议", "开会", "日程", "预约", "面试", "答辩", "meeting", "appointment")
    if not any(word in text.lower() for word in intent_words):
        return {
            "calendar_suggestion": {},
            "trace_events": _event("suggest_calendar", detected=False),
        }

    timezone = ZoneInfo("Asia/Shanghai")
    received_at = email.get("received_at")
    try:
        base = datetime.fromisoformat(received_at).astimezone(timezone) if received_at else datetime.now(timezone)
    except (TypeError, ValueError):
        base = datetime.now(timezone)

    period = ""
    date_parts: tuple[int, int, int] | None = None
    time_parts: tuple[int, int] | None = None
    absolute = re.search(
        r"(?:(20\d{2})[年\-/])?(\d{1,2})[月\-/](\d{1,2})日?"
        r"[^\d]{0,12}?(上午|下午|晚上)?\s*(\d{1,2})(?::|点)(\d{1,2})?",
        text,
    )
    if absolute:
        year = int(absolute.group(1) or base.year)
        date_parts = (year, int(absolute.group(2)), int(absolute.group(3)))
        period = absolute.group(4) or ""
        time_parts = (int(absolute.group(5)), int(absolute.group(6) or 0))
    else:
        relative = re.search(
            r"(明天|后天)[^\d]{0,12}?(上午|下午|晚上)?\s*(\d{1,2})(?::|点)(\d{1,2})?",
            text,
        )
        if relative:
            target = base + timedelta(days=1 if relative.group(1) == "明天" else 2)
            date_parts = (target.year, target.month, target.day)
            period = relative.group(2) or ""
            time_parts = (int(relative.group(3)), int(relative.group(4) or 0))

    if date_parts is None or time_parts is None:
        return {
            "calendar_suggestion": {},
            "trace_events": _event(
                "suggest_calendar", detected=False, reason="missing_explicit_datetime"
            ),
        }

    hour, minute = time_parts
    if period in {"下午", "晚上"} and hour < 12:
        hour += 12
    if period == "上午" and hour == 12:
        hour = 0
    try:
        start_at = datetime(*date_parts, hour, minute, tzinfo=timezone)
    except ValueError:
        return {
            "calendar_suggestion": {},
            "trace_events": _event(
                "suggest_calendar", detected=False, reason="invalid_datetime"
            ),
        }
    duration_match = re.search(r"(\d+)\s*(分钟|小时)", text)
    duration = 60
    if duration_match:
        duration = int(duration_match.group(1))
        if duration_match.group(2) == "小时":
            duration *= 60
    suggestion = {
        "action": "create",
        "source": "email_agent",
        "source_email_id": email.get("message_id"),
        "event": {
            "title": email.get("subject") or "邮件日程",
            "start_at": start_at.isoformat(),
            "end_at": (start_at + timedelta(minutes=duration)).isoformat(),
            "timezone": "Asia/Shanghai",
            "attendees": [email.get("from")] if email.get("from") else [],
            "description": f"根据邮件建议创建；来源：{email.get('from', '未知发件人')}",
        },
    }
    return {
        "calendar_suggestion": suggestion,
        "trace_events": _event(
            "suggest_calendar",
            detected=True,
            start_at=suggestion["event"]["start_at"],
        ),
    }


def make_draft_reply(model: MockModel):
    def draft_reply(state: MailAgentState) -> dict[str, Any]:
        result = model.draft(state["email"], state.get("retrieved_memories", []))
        return {
            "draft": result.body,
            "draft_metadata": {
                "provider": result.provider,
                "warning": result.warning,
                "applied_memory_ids": result.applied_memory_ids,
            },
            "trace_events": _event(
                "draft_reply",
                provider=result.provider,
                warning=result.warning,
                applied_memory_ids=result.applied_memory_ids,
            ),
        }

    return draft_reply


def review_action(state: MailAgentState) -> dict[str, Any]:
    action = "send_email" if state["classification"] == "DRAFT" else "manual_review"
    request = {
        "action": action,
        "risk_level": state["risk_level"],
        "reason_codes": (
            (["SEND_EXTERNAL_MESSAGE"] if action == "send_email" else ["HIGH_RISK_CONTENT"])
            + [
                item["rule_code"]
                for item in state.get("applied_rules", [])
                if item["rule_code"] != "HIGH_RISK_CONTENT"
            ]
        ),
        "payload": {
            "to": state["email"]["from"],
            "subject": f"Re: {state['email']['subject']}",
            "body": state.get("draft"),
        },
        "original_email": {
            "from": state["email"]["from"],
            "from_name": state["email"].get("from_name"),
            "subject": state["email"]["subject"],
            "body": state["email"]["body"],
        },
        "used_memories": [
            item["memory_id"] for item in state.get("retrieved_memories", [])
        ],
        "memory_evidence": [
            {
                "memory_id": item["memory_id"],
                "memory_type": item["memory_type"],
                "content": item["content"],
                "score": item.get("score", 1.0),
                "source_type": item.get("source_type", "fixture"),
                "source_id": item.get("source_id"),
                "status": item.get("status", "active"),
                "evidence_group": item.get("evidence_group", "relevant"),
                "match_reason": item.get("match_reason"),
                "contact_match": item.get("contact_match", False),
            }
            for item in state.get("retrieved_memories", [])
        ],
        "detected_tasks": state.get("detected_tasks", []),
        "priority": state.get("priority", "normal"),
        "priority_reasons": state.get("priority_reasons", []),
        "plan": state.get("plan", {}),
        "draft_warning": state.get("draft_metadata", {}).get("warning"),
    }
    raw_decision = interrupt(request)
    decision = ApprovalDecision.model_validate(raw_decision)
    update: dict[str, Any] = {
        "approval": decision.model_dump(),
        "trace_events": _event("review_action", decision=decision.decision),
    }
    if decision.edited_draft is not None:
        update["draft"] = decision.edited_draft
    return update


def make_execute_mock_action(provider: MailProvider | None = None):
    """创建只允许已批准草稿调用 Provider 的执行节点。"""

    provider = provider or MockMailProvider()

    def execute_mock_action(state: MailAgentState) -> dict[str, Any]:
        approval = state["approval"]
        is_model_draft = state["classification"] == "DRAFT"
        is_manual_high_risk_reply = (
            state["classification"] == "ESCALATE"
            and bool(approval.get("edited_draft"))
        )
        should_send = (
            approval["decision"] == "approve"
            and (is_model_draft or is_manual_high_risk_reply)
        )
        if should_send:
            result = provider.send_reply(
                {
                    "account_id": state["account_id"],
                    "to": state["email"]["from"],
                    "subject": f"Re: {state['email']['subject']}",
                    "body": state["draft"],
                    "in_reply_to": state["email"].get("internet_message_id"),
                    "references": state["email"].get("references", []),
                },
                idempotency_key=f"{state['thread_id']}:send_email",
            )
        else:
            result = {
                "provider": getattr(provider, "provider_name", "unknown"),
                "executed": False,
                "status": "skipped",
                "message_id": None,
                "idempotency_key": f"{state['thread_id']}:send_email",
            }
        return {
            "execution_result": result,
            "trace_events": _event(
                "execute_mock_action",
                action_status=result["status"],
                send_mode=(
                    "manual_high_risk_reply"
                    if is_manual_high_risk_reply
                    else "approved_draft"
                    if is_model_draft
                    else "no_send"
                ),
            ),
        }

    return execute_mock_action


def make_update_memory(
    memory_writer: Callable[[dict[str, Any]], None] | None = None,
):
    """创建可选写入 SQLite 候选记忆的更新节点。"""

    def update_memory(state: MailAgentState) -> dict[str, Any]:
        approval = state.get("approval", {})
        candidate_created = bool(
            approval.get("edited_draft") or approval.get("feedback")
        )
        if candidate_created and memory_writer:
            memory_writer(dict(state))
        return {
            "trace_events": _event(
                "update_memory",
                episodic_memory_created=bool(approval),
                candidate_memory_created=candidate_created,
            )
        }

    return update_memory
