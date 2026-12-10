"""测试端到端邮件处理流程。Tests for the end-to-end mail workflow."""

from langgraph.types import Command

from app.graph import build_graph
from app.mock_data import MOCK_EMAILS, initial_state


def test_complete_draft_flow_has_full_ordered_trace():
    graph = build_graph()
    config = {"configurable": {"thread_id": "full-flow"}}
    graph.invoke(initial_state(thread_id="full-flow"), config=config)

    final = graph.invoke(
        Command(
            resume={
                "decision": "approve",
                "edited_draft": "王老师，您好！演示版本会在周五前提交。",
            }
        ),
        config=config,
    )

    assert final["draft"] == "王老师，您好！演示版本会在周五前提交。"
    assert [event["node"] for event in final["trace_events"]] == [
        "parse_email",
        "triage_email",
        "extract_tasks",
        "plan_actions",
        "retrieve_memory",
        "apply_memory_rules",
        "retrieve_documents",
        "assess_priority",
        "suggest_calendar",
        "draft_reply",
        "review_action",
        "execute_mock_action",
        "update_memory",
    ]
    assert final["trace_events"][-1]["candidate_memory_created"] is True


def test_ignore_flow_finishes_without_draft_or_approval():
    graph = build_graph()
    config = {"configurable": {"thread_id": "ignore-flow"}}

    final = graph.invoke(
        initial_state(MOCK_EMAILS["ignore"], thread_id="ignore-flow"),
        config=config,
    )

    assert final["classification"] == "IGNORE"
    assert "draft" not in final
    assert "__interrupt__" not in final
    assert [event["node"] for event in final["trace_events"]] == [
        "parse_email",
        "triage_email",
        "extract_tasks",
        "plan_actions",
        "assess_priority",
        "update_memory",
    ]


def test_verification_code_flow_finishes_without_draft_or_approval():
    graph = build_graph()
    email = {
        "message_id": "verification-code",
        "account_id": "mock-account",
        "from": "security@example.com",
        "subject": "您的安全代码：796534",
        "body": "这是您的登录验证码，请勿回复或向他人分享。",
    }

    final = graph.invoke(
        initial_state(email, thread_id="verification-code-flow"),
        config={"configurable": {"thread_id": "verification-code-flow"}},
    )

    assert final["classification"] == "NOTIFY"
    assert "draft" not in final
    assert "__interrupt__" not in final
    assert [event["node"] for event in final["trace_events"]] == [
        "parse_email",
        "triage_email",
        "extract_tasks",
        "plan_actions",
        "assess_priority",
        "update_memory",
    ]


def test_system_push_flow_finishes_without_draft_or_approval():
    graph = build_graph()
    email = {
        "message_id": "system-push",
        "account_id": "mock-account",
        "from": "follow-suggestions@mail.instagram.com",
        "subject": "为你推荐更多账户",
        "body": "你可能有 1 条通知未读。此邮件发给 user@example.com，请退订。",
    }

    final = graph.invoke(
        initial_state(email, thread_id="system-push-flow"),
        config={"configurable": {"thread_id": "system-push-flow"}},
    )

    # 关注推荐属 IGNORE（无需行动、无需知晓）；关键断言是"不产生草稿与审批"。
    assert final["classification"] == "IGNORE"
    assert "draft" not in final
    assert "__interrupt__" not in final


def test_bulk_or_explicit_no_reply_flow_never_creates_approval():
    graph = build_graph()
    messages = [
        {
            "message_id": "bulk-announcement",
            "account_id": "mock-account",
            "from": "team@example.com",
            "subject": "群发公告",
            "body": "请回复确认收到。",
            "list_id": "announcements.example.com",
        },
        {
            "message_id": "explicit-no-reply",
            "account_id": "mock-account",
            "from": "finance@example.com",
            "subject": "活动提醒",
            "body": "明天活动开始，本邮件无需回复。",
        },
    ]

    for index, email in enumerate(messages):
        thread_id = f"no-reply-flow-{index}"
        final = graph.invoke(
            initial_state(email, thread_id=thread_id),
            config={"configurable": {"thread_id": thread_id}},
        )

        assert final["classification"] == "NOTIFY"
        assert "draft" not in final
        assert "__interrupt__" not in final
        assert [event["node"] for event in final["trace_events"]] == [
            "parse_email",
            "triage_email",
            "extract_tasks",
            "plan_actions",
            "assess_priority",
            "update_memory",
        ]


def test_bulk_high_risk_email_reaches_manual_review():
    graph = build_graph()
    email = {
        "message_id": "bulk-high-risk",
        "account_id": "mock-account",
        "from": "finance@example.com",
        "subject": "合同款变更",
        "body": "请把合同款转账到新账号。",
        "precedence": "bulk",
    }

    result = graph.invoke(
        initial_state(email, thread_id="bulk-high-risk-flow"),
        config={"configurable": {"thread_id": "bulk-high-risk-flow"}},
    )

    assert result["classification"] == "ESCALATE"
    assert result["risk_level"] == "high"
    assert "__interrupt__" in result
    request = result["__interrupt__"][0].value
    assert request["action"] == "manual_review"
    assert "HIGH_RISK_CONTENT" in request["reason_codes"]
    assert "draft" not in result
    assert [event["node"] for event in result["trace_events"]] == [
        "parse_email",
        "triage_email",
        "extract_tasks",
        "plan_actions",
        "retrieve_memory",
        "apply_memory_rules",
        "assess_priority",
    ]
