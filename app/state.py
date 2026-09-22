"""阶段0所有节点共享的状态。State shared by every stage 0 node."""

from __future__ import annotations

from operator import add
from typing import Annotated, Any, TypedDict


class MailAgentState(TypedDict, total=False):
    """Minimal state required by the project baseline."""

    # 一次邮件处理任务的基础标识。
    user_id: str
    account_id: str
    thread_id: str

    # 节点之间持续传递和补充的业务数据。
    email: dict[str, Any]
    classification: str
    risk_level: str
    retrieved_memories: list[dict[str, Any]]
    applied_rules: list[dict[str, Any]]
    draft: str
    draft_metadata: dict[str, Any]
    calendar_suggestion: dict[str, Any]

    # 人工审批和执行结果
    approval: dict[str, Any]
    execution_result: dict[str, Any]

    # 使用 add reducer 合并各节点返回的轨迹，而不是覆盖已有记录。
    trace_events: Annotated[list[dict[str, Any]], add]
