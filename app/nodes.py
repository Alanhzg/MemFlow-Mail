"""阶段0节点与人工审批中断。Stage 0 nodes and the HITL interrupt."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from contextlib import ExitStack
from datetime import timedelta
from typing import Any

from langgraph.types import interrupt

from app.chinese_datetime import base_datetime, local_timezone, parse_datetime_in_text
from app.citations import build_citations
from app.local_docs import LocalDocStore
from app.mock_data import MOCK_MEMORIES
from app.mock_model import MockModel
from app.priority import assess_email_priority
from app.providers.mail import MailProvider, MockMailProvider
from app.risk import has_high_risk_content
from app.schemas import ApprovalDecision
from app.state import MailAgentState
from app.tasks import extract_email_tasks
from app.telemetry import current_trace_id, set_span_attribute, span
from app.tool_registry import build_action_plan, validate_action_plan

logger = logging.getLogger(__name__)


def _event(node: str, **details: Any) -> list[dict[str, Any]]:
    """创建统一格式的节点轨迹事件。

    追踪启用时会带上当前 ``trace_id``，使产品侧时间线（trace_events）与
    工程侧追踪（OTel span）可通过同一 ID 对齐。关闭时为 ``None``，不影响结构。
    """

    event: dict[str, Any] = {"node": node, "status": "completed", **details}
    trace_id = current_trace_id()
    if trace_id is not None:
        event["trace_id"] = trace_id
    return [event]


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


def make_retrieve_documents(store: LocalDocStore | None = None):
    """创建本地文档检索节点。

    白名单未配置时直接返回空结果，图结构不变、主链路行为不变。
    邮件正文与标题一起作为查询：正文往往包含具体事项，标题包含主题。
    """

    def retrieve_documents(state: MailAgentState) -> dict[str, Any]:
        if store is None or not store.enabled:
            return {"retrieved_documents": []}
        email = state.get("email", {})
        query = " ".join(
            part
            for part in (
                email.get("subject", ""),
                (email.get("body") or "")[:500],
            )
            if part
        )
        try:
            hits = store.search(query)
        except Exception as exc:  # 检索失败不应拖垮整条草稿链路
            logger.warning("doc search failed: %s", type(exc).__name__)
            return {
                "retrieved_documents": [],
                "trace_events": _event(
                    "retrieve_documents", count=0, error=type(exc).__name__
                ),
            }
        documents = [
            {
                "path": hit.path,
                "title": hit.title,
                "snippet": hit.snippet,
                "score": hit.score,
                "terms": hit.terms,
            }
            for hit in hits
        ]
        return {
            "retrieved_documents": documents,
            "trace_events": _event("retrieve_documents", count=len(documents)),
        }

    return retrieve_documents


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

    base = base_datetime(email)
    start_at = parse_datetime_in_text(text, base)
    if start_at is None:
        return {
            "calendar_suggestion": {},
            "trace_events": _event(
                "suggest_calendar", detected=False, reason="missing_explicit_datetime"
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
            "timezone": local_timezone().key,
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
    """构建草稿节点。

    当图以 `stream_mode="custom"` 运行时，模型支持流式的话会通过
    `get_stream_writer()` 逐块推送文本，前端即可增量渲染；普通 `invoke`
    路径没有 writer，自动退回一次性生成，行为与之前完全一致。
    """

    def draft_reply(state: MailAgentState) -> dict[str, Any]:
        writer = _stream_writer_or_none()
        email = state["email"]
        memories = state.get("retrieved_memories", [])
        documents = state.get("retrieved_documents", [])

        if writer is not None and hasattr(model, "draft_stream"):
            try:
                pieces: list[str] = []
                metadata: dict[str, Any] = {}
                # 用 ExitStack 管理 span：无论流式正常结束还是中途抛异常都会关闭，
                # 手动 __enter__/__exit__ 在异常路径下会泄漏未结束的 span。
                with ExitStack() as stack:
                    stack.enter_context(
                        span(
                            "model.draft",
                            **{
                                "model.provider": getattr(model, "provider_name", "mock"),
                                "model.stream": True,
                            },
                        )
                    )
                    for piece in model.draft_stream(
                        email,
                        memories,
                        metadata_sink=metadata,
                        documents=documents,
                    ):
                        pieces.append(piece)
                        writer({"kind": "draft_delta", "value": piece})
                body = "".join(pieces).strip()
                if not body:
                    raise ValueError("流式草稿为空")
                # 元数据由模型自己回传，保证与一次性生成完全同源
                provider = getattr(model, "provider_name", "mock")
                applied = list(metadata.get("applied_memory_ids") or [])
                usage = metadata.get("usage")
                citations = build_citations(
                    memories=memories,
                    applied_memory_ids=applied,
                    documents=documents,
                    draft=body,
                )
                writer({"kind": "draft_done", "value": body})
                return {
                    "draft": body,
                    "draft_metadata": {
                        "provider": provider,
                        "warning": None,
                        "applied_memory_ids": applied,
                        "usage": usage,
                        "citations": citations,
                        "streamed": True,
                    },
                    "trace_events": _event("draft_reply", provider=provider, streamed=True),
                }
            except Exception as exc:  # 流式中断无法回收已推送内容，退化为一次性生成
                logger.warning("stream draft failed, fallback to non-stream: %s", type(exc).__name__)
                if writer is not None:
                    writer({"kind": "draft_reset"})

        with span("model.draft", **{"model.provider": getattr(model, "provider_name", "mock")}):
            result = model.draft(email, memories, documents)
            usage = result.usage.model_dump() if result.usage is not None else None
            if usage:
                set_span_attribute("tokens.prompt", usage.get("prompt_tokens"))
                set_span_attribute("tokens.completion", usage.get("completion_tokens"))
                set_span_attribute("tokens.cached", usage.get("cached_tokens"))
        citations = build_citations(
            memories=memories,
            applied_memory_ids=result.applied_memory_ids,
            documents=documents,
            draft=result.body,
        )
        return {
            "draft": result.body,
            "draft_metadata": {
                "provider": result.provider,
                "warning": result.warning,
                "applied_memory_ids": result.applied_memory_ids,
                "usage": usage,
                "citations": citations,
                "streamed": False,
            },
            "trace_events": _event(
                "draft_reply",
                provider=result.provider,
                warning=result.warning,
                applied_memory_ids=result.applied_memory_ids,
                prompt_tokens=(usage or {}).get("prompt_tokens"),
                completion_tokens=(usage or {}).get("completion_tokens"),
            ),
        }

    return draft_reply


def _stream_writer_or_none() -> Callable[[dict[str, Any]], None] | None:
    """取当前节点可用的流式写入器；非流式执行时返回 None。"""

    try:
        from langgraph.config import get_stream_writer

        return get_stream_writer()
    except Exception:
        return None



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
        "draft_citations": state.get("draft_metadata", {}).get("citations", []),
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
