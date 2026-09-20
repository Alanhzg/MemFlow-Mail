"""演示草稿邮件的暂停、模拟审批和恢复。Demo a DRAFT email pause and resume."""

from pprint import pprint

from langgraph.types import Command

from app.graph import build_graph
from app.mock_data import initial_state


def main() -> None:
    """演示 DRAFT 邮件暂停、批准和恢复的完整过程。"""

    graph = build_graph()
    thread_id = "stage-0-demo"
    config = {"configurable": {"thread_id": thread_id}}

    print("1) 启动模拟邮件流程")
    # 首次执行应在 review_action 节点暂停。
    paused = graph.invoke(initial_state(thread_id=thread_id), config=config)
    interrupts = paused.get("__interrupt__", ())
    if not interrupts:
        raise RuntimeError("Expected review_action to pause the graph")
    print("2) review_action 已暂停，审批请求：")
    pprint(interrupts[0].value)

    print("3) 传入模拟批准结果并用同一 thread_id 恢复")
    # 必须复用相同 thread_id，LangGraph 才能找到先前检查点。
    final_state = graph.invoke(
        Command(resume={"decision": "approve", "feedback": "模拟批准"}),
        config=config,
    )
    print("4) 流程完成，最终状态：")
    pprint(final_state)


if __name__ == "__main__":
    main()
