"""邮件分类后的条件路由。Conditional routing after email triage."""

from app.state import MailAgentState


def route_after_triage(state: MailAgentState) -> str:
    """根据分类选择后续节点，避免无须回复的邮件生成草稿。"""

    routes = {
        "DRAFT": "retrieve_memory",
        "ESCALATE": "retrieve_memory",
        "IGNORE": "assess_priority",
        "NOTIFY": "assess_priority",
    }
    classification = state.get("classification")
    try:
        return routes[classification]
    except KeyError as exc:
        raise ValueError(f"Unsupported classification: {classification!r}") from exc


def route_after_memory_rules(state: MailAgentState) -> str:
    """优先级评估后按分类继续处理；优先级本身不绕过安全路由。"""

    routes = {
        "DRAFT": "suggest_calendar",
        "ESCALATE": "review_action",
        "IGNORE": "update_memory",
        "NOTIFY": "update_memory",
    }
    classification = state.get("classification")
    try:
        return routes[classification]
    except KeyError as exc:
        raise ValueError(
            f"Unsupported post-memory classification: {classification!r}"
        ) from exc


def route_to_documents(state: MailAgentState) -> str:
    """只有 DRAFT 需要外部资料；其余分类不进检索节点，保持原路径。"""

    return "retrieve_documents" if state.get("classification") == "DRAFT" else "assess_priority"
