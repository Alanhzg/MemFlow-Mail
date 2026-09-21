"""测试人工审批暂停和恢复。Tests for HITL pause and resume."""

from langgraph.types import Command

from app.graph import build_graph
from app.mock_data import MOCK_EMAILS, initial_state


def _config(thread_id):
    return {"configurable": {"thread_id": thread_id}}


def test_draft_pauses_with_structured_approval_request():
    graph = build_graph()
    config = _config("hitl-pause")

    paused = graph.invoke(initial_state(thread_id="hitl-pause"), config=config)

    assert paused["classification"] == "DRAFT"
    assert "execution_result" not in paused
    assert len(paused["__interrupt__"]) == 1
    request = paused["__interrupt__"][0].value
    assert request["action"] == "send_email"
    assert request["payload"]["to"] == "teacher@example.com"
    assert request["used_memories"] == ["mem-001"]


def test_approval_resumes_same_thread_and_executes_mock_send():
    graph = build_graph()
    config = _config("hitl-approve")
    graph.invoke(initial_state(thread_id="hitl-approve"), config=config)

    final = graph.invoke(Command(resume={"decision": "approve"}), config=config)

    assert final["approval"]["decision"] == "approve"
    assert final["execution_result"]["executed"] is True
    assert final["execution_result"]["status"] == "sent"


def test_rejection_resumes_without_execution():
    graph = build_graph()
    config = _config("hitl-reject")
    graph.invoke(initial_state(thread_id="hitl-reject"), config=config)

    final = graph.invoke(
        Command(resume={"decision": "reject", "feedback": "暂不发送"}),
        config=config,
    )

    assert final["execution_result"]["executed"] is False
    assert final["execution_result"]["status"] == "skipped"


def test_high_risk_email_sends_only_user_written_reply():
    graph = build_graph()
    config = _config("high-risk-manual-reply")
    paused = graph.invoke(
        initial_state(MOCK_EMAILS["escalate"], thread_id="high-risk-manual-reply"),
        config=config,
    )

    assert paused["__interrupt__"][0].value["action"] == "manual_review"
    assert paused["__interrupt__"][0].value["payload"]["body"] is None

    final = graph.invoke(
        Command(
            resume={
                "decision": "approve",
                "edited_draft": "已收到账号变更请求。在完成线下核验前，不会进行转账。",
            }
        ),
        config=config,
    )

    assert final["execution_result"]["executed"] is True
    assert final["execution_result"]["status"] == "sent"
    assert final["trace_events"][-2]["send_mode"] == "manual_high_risk_reply"


def test_high_risk_email_can_be_marked_handled_without_sending():
    graph = build_graph()
    config = _config("high-risk-handled")
    graph.invoke(
        initial_state(MOCK_EMAILS["escalate"], thread_id="high-risk-handled"),
        config=config,
    )

    final = graph.invoke(Command(resume={"decision": "approve"}), config=config)

    assert final["execution_result"]["executed"] is False
    assert final["execution_result"]["status"] == "skipped"
    assert final["trace_events"][-2]["send_mode"] == "no_send"
