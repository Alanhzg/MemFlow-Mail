"""阶段0所有节点共享的状态。State shared by every stage 0 node."""

from __future__ import annotations

from operator import add
from typing import Annotated, Any, TypedDict


class MailAgentState(TypedDict, total=False):
    """Minimal state required by the project baseline."""

    user_id: str
    account_id: str
    thread_id: str

    email: dict[str, Any]
    classification: str
    risk_level: str
    priority: str
    priority_reasons: list[dict[str, Any]]
    detected_tasks: list[dict[str, Any]]
    plan: dict[str, Any]
    retrieved_memories: list[dict[str, Any]]
    retrieved_documents: list[dict[str, Any]]
    applied_rules: list[dict[str, Any]]
    draft: str
    draft_metadata: dict[str, Any]
    calendar_suggestion: dict[str, Any]

    approval: dict[str, Any]
    execution_result: dict[str, Any]

    trace_events: Annotated[list[dict[str, Any]], add]
