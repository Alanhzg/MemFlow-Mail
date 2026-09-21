"""阶段0演示和测试使用的模拟数据。Mock data used by the stage 0 demo and tests."""

# 默认演示邮件会被稳定分类为 DRAFT。
MOCK_DRAFT_EMAIL = {
    "message_id": "mock-001",
    "from": "teacher@example.com",
    "from_name": "王老师",
    "to": ["student@example.com"],
    "subject": "项目进度确认",
    "body": "请回复本周项目进度，并确认周五前能否提交演示版本。",
}

# 四类样例分别覆盖阶段0的全部分类路由。
MOCK_EMAILS = {
    "draft": MOCK_DRAFT_EMAIL,
    "ignore": {
        "message_id": "mock-002",
        "from": "offers@example.com",
        "subject": "限时优惠广告",
        "body": "全场五折。如不希望收到请 unsubscribe。",
    },
    "notify": {
        "message_id": "mock-003",
        "from": "system@example.com",
        "subject": "系统通知：构建完成",
        "body": "状态更新：测试任务已经完成，无需回复。",
    },
    "escalate": {
        "message_id": "mock-004",
        "from": "finance@example.com",
        "subject": "付款账号变更",
        "body": "请将合同款转账到新的账号。",
    },
}

# 阶段0使用固定内存数据模拟长期记忆检索结果。
MOCK_MEMORIES = [
    {
        "memory_id": "mem-001",
        "memory_type": "semantic",
        "content": "回复老师时保持简短、正式",
        "source_id": "stage-0-fixture",
        "score": 1.0,
    }
]


def initial_state(email: dict | None = None, thread_id: str = "demo-thread") -> dict:
    """创建一次图执行所需的最小初始状态。"""

    selected_email = dict(email or MOCK_DRAFT_EMAIL)
    return {
        "user_id": "user-demo",
        "account_id": selected_email.get("account_id", "account-mock"),
        "thread_id": thread_id,
        "email": selected_email,
        "trace_events": [],
    }
