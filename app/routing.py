"""邮件分类后的条件路由。Conditional routing after email triage."""

from app.state import MailAgentState


def route_after_triage(state: MailAgentState) -> str:
    """根据分类选择后续节点，避免无须回复的邮件生成草稿。"""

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
        raise ValueError(f"Unsupported classification: {classification!r}") from exc
