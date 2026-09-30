"""邮件智能体可选择的工具及结构化处理计划。"""

from __future__ import annotations

from typing import Any


TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "memory.search": {
        "label": "检索相关记忆",
        "effect": "read",
        "requires_approval": False,
    },
    "policy.check": {
        "label": "应用安全规则",
        "effect": "compute",
        "requires_approval": False,
    },
    "calendar.detect": {
        "label": "检查日程信息",
        "effect": "compute",
        "requires_approval": False,
    },
    "model.draft": {
        "label": "生成回复草稿",
        "effect": "compute",
        "requires_approval": False,
    },
    "approval.request": {
        "label": "请求人工审批",
        "effect": "human_gate",
        "requires_approval": False,
    },
    "mail.send": {
        "label": "发送邮件",
        "effect": "external_write",
        "requires_approval": True,
    },
    "audit.record": {
        "label": "记录处理结果",
        "effect": "local_write",
        "requires_approval": False,
    },
}


def _step(order: int, tool: str, action: str, reason: str) -> dict[str, Any]:
    definition = TOOL_REGISTRY[tool]
    return {
        "order": order,
        "tool": tool,
        "tool_label": definition["label"],
        "action": action,
        "reason": reason,
        "effect": definition["effect"],
        "requires_approval": definition["requires_approval"],
        "status": "planned",
    }


def build_action_plan(state: dict[str, Any]) -> dict[str, Any]:
    """按分类选择最小工具集合；计划本身不执行任何外部写操作。"""

    classification = str(state.get("classification", ""))
    task_count = len(state.get("detected_tasks", []))
    if classification == "DRAFT":
        steps = [
            _step(1, "memory.search", "查找与发件人和主题相关的已确认记忆", "草稿需要遵守历史偏好"),
            _step(2, "policy.check", "检查记忆中的安全规则", "规则只能维持或提高风险"),
            _step(3, "calendar.detect", "检查邮件是否包含明确日程", "有明确日期和时间时生成待审批建议"),
            _step(4, "model.draft", "生成可编辑的回复草稿", "邮件需要回复且风险允许生成草稿"),
            _step(5, "approval.request", "等待用户检查收件人、待办和正文", "任何外发邮件都必须先经人工确认"),
            _step(6, "mail.send", "仅在用户批准后发送最终正文", "这是有外部副作用的操作"),
        ]
        goal = "生成一份可审核的回复草稿"
    elif classification == "ESCALATE":
        steps = [
            _step(1, "memory.search", "查找相关历史和安全规则", "人工处理前需要完整上下文"),
            _step(2, "policy.check", "确认高风险处理边界", "禁止自动生成或发送高风险回复"),
            _step(3, "approval.request", "交由用户判断并按需手写回复", "高风险邮件必须人工决定"),
            _step(4, "mail.send", "仅发送用户亲自确认的正文", "这是有外部副作用的操作"),
        ]
        goal = "收集上下文并交由用户处理高风险邮件"
    elif classification in {"IGNORE", "NOTIFY"}:
        steps = [
            _step(1, "audit.record", "记录分类和提取结果", "邮件无须回复或外部操作"),
        ]
        goal = "记录无需回复的邮件处理结果"
    else:
        raise ValueError(f"Unsupported classification for planning: {classification!r}")
    return {
        "goal": goal,
        "classification": classification,
        "task_count": task_count,
        "steps": steps,
    }


def validate_action_plan(plan: dict[str, Any]) -> None:
    """拒绝未知工具，并确保所有外部写操作保留审批边界。"""

    for step in plan.get("steps", []):
        tool = step.get("tool")
        if tool not in TOOL_REGISTRY:
            raise ValueError(f"Unknown tool in plan: {tool!r}")
        definition = TOOL_REGISTRY[tool]
        if definition["effect"] == "external_write" and not step.get("requires_approval"):
            raise ValueError(f"External write tool must require approval: {tool}")
