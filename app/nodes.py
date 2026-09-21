"""阶段0节点与人工审批中断。Stage 0 nodes and the HITL interrupt."""

from __future__ import annotations

from typing import Any, Callable

from langgraph.types import interrupt

from app.mock_data import MOCK_MEMORIES
from app.mock_model import MockModel
from app.providers.mail import MailProvider, MockMailProvider
from app.schemas import ApprovalDecision
from app.state import MailAgentState


def _event(node: str, **details: Any) -> list[dict[str, Any]]:
    """创建统一格式的节点轨迹事件。"""

    return [{"node": node, "status": "completed", **details}]


def parse_email(state: MailAgentState) -> dict[str, Any]:
    # 阶段0不解析 MIME，只检查 Mock 邮件的最小必填字段。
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
    # 使用工厂函数注入模型，后续可替换实现而不改动图结构。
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


def make_retrieve_memory(
    memory_reader: Callable[
        [str, str | None, dict[str, Any]], list[dict[str, Any]]
    ]
    | None = None,
):
    """创建可注入 SQLite 记忆读取器的检索节点。"""

    def retrieve_memory(state: MailAgentState) -> dict[str, Any]:
        # 阶段0继续使用固定数据；阶段3按账户、联系人和邮件内容检索。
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


def make_draft_reply(model: MockModel):
    def draft_reply(state: MailAgentState) -> dict[str, Any]:
        result = model.draft(state["email"], state.get("retrieved_memories", []))
        return {
            "draft": result.body,
            "draft_metadata": {
                "provider": result.provider,
                "warning": result.warning,
            },
            "trace_events": _event(
                "draft_reply",
                provider=result.provider,
                warning=result.warning,
            ),
        }

    return draft_reply


def review_action(state: MailAgentState) -> dict[str, Any]:
    # DRAFT 审批模型草稿；高风险邮件允许用户自己填写回复或只标记已处理。
    action = "send_email" if state["classification"] == "DRAFT" else "manual_review"
    request = {
        "action": action,
        "risk_level": state["risk_level"],
        "reason_codes": (
            ["SEND_EXTERNAL_MESSAGE"] if action == "send_email" else ["HIGH_RISK_CONTENT"]
        ),
        "payload": {
            "to": state["email"]["from"],
            "subject": f"Re: {state['email']['subject']}",
            "body": state.get("draft"),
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
            }
            for item in state.get("retrieved_memories", [])
        ],
        "draft_warning": state.get("draft_metadata", {}).get("warning"),
    }
    # interrupt 会保存检查点；恢复时返回 Command(resume=...) 中的数据。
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
        # 高风险邮件只有在用户亲自填写正文并批准后才能调用真实 Provider。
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
