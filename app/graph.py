"""最小邮件工作流的 LangGraph 构建。LangGraph construction for the minimal workflow."""

from collections.abc import Callable
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.local_docs import LocalDocStore
from app.mock_model import MockModel
from app.nodes import (
    apply_memory_rules,
    assess_priority,
    extract_tasks,
    make_draft_reply,
    make_execute_mock_action,
    make_retrieve_documents,
    make_retrieve_memory,
    make_triage_email,
    make_update_memory,
    parse_email,
    plan_actions,
    review_action,
    suggest_calendar,
)
from app.providers.mail import MailProvider
from app.routing import (
    route_after_memory_rules,
    route_after_triage,
    route_to_documents,
)
from app.state import MailAgentState
from app.timing import with_timing


def build_graph(
    model: MockModel | None = None,
    checkpointer: Any | None = None,
    provider: MailProvider | None = None,
    memory_reader: Callable[
        [str, str | None, dict[str, Any]], list[dict[str, Any]]
    ]
    | None = None,
    memory_writer: Callable[[dict[str, Any]], None] | None = None,
    doc_store: LocalDocStore | None = None,
):
    """构建支持内存或 SQLite 检查点的邮件处理图。"""

    model = model or MockModel()
    builder = StateGraph(MailAgentState)

    # 统一在图构建层包裹计时，节点自身保持纯粹，也不会因为新增节点而漏测。
    builder.add_node("parse_email", with_timing(parse_email))
    builder.add_node("triage_email", with_timing(make_triage_email(model)))
    builder.add_node("extract_tasks", with_timing(extract_tasks))
    builder.add_node("plan_actions", with_timing(plan_actions))
    builder.add_node("retrieve_memory", with_timing(make_retrieve_memory(memory_reader)))
    builder.add_node(
        "retrieve_documents", with_timing(make_retrieve_documents(doc_store))
    )
    builder.add_node("apply_memory_rules", with_timing(apply_memory_rules))
    builder.add_node("assess_priority", with_timing(assess_priority))
    builder.add_node("suggest_calendar", with_timing(suggest_calendar))
    builder.add_node("draft_reply", with_timing(make_draft_reply(model)))
    builder.add_node("review_action", with_timing(review_action))
    builder.add_node("execute_mock_action", with_timing(make_execute_mock_action(provider)))
    builder.add_node("update_memory", with_timing(make_update_memory(memory_writer)))

    builder.add_edge(START, "parse_email")
    builder.add_edge("parse_email", "triage_email")
    builder.add_edge("triage_email", "extract_tasks")
    builder.add_edge("extract_tasks", "plan_actions")
    builder.add_conditional_edges(
        "plan_actions",
        route_after_triage,
        {
            "retrieve_memory": "retrieve_memory",
            "assess_priority": "assess_priority",
        },
    )
    builder.add_edge("retrieve_memory", "apply_memory_rules")
    builder.add_conditional_edges(
        "apply_memory_rules",
        route_to_documents,
        {
            "retrieve_documents": "retrieve_documents",
            "assess_priority": "assess_priority",
        },
    )
    builder.add_edge("retrieve_documents", "assess_priority")
    builder.add_conditional_edges(
        "assess_priority",
        route_after_memory_rules,
        {
            "suggest_calendar": "suggest_calendar",
            "review_action": "review_action",
            "update_memory": "update_memory",
        },
    )
    builder.add_edge("suggest_calendar", "draft_reply")
    builder.add_edge("draft_reply", "review_action")
    builder.add_edge("review_action", "execute_mock_action")
    builder.add_edge("execute_mock_action", "update_memory")
    builder.add_edge("update_memory", END)

    return builder.compile(
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver()
    )
