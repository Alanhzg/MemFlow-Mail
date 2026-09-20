"""阶段1本地工作台。Stage 1 local Streamlit workspace."""

from __future__ import annotations

from typing import Any

import streamlit as st

from app.service import MailWorkflowService
from app.settings import Settings


st.set_page_config(page_title="MemFlow Mail", page_icon="✉️", layout="wide")


@st.cache_resource
def get_service(db_path: str) -> MailWorkflowService:
    """一个 Streamlit 进程复用同一个图和 SQLite 连接。"""

    return MailWorkflowService(db_path)


settings = Settings()
service = get_service(str(settings.db_path))


def _message_label(message: dict[str, Any]) -> str:
    return f"{message['subject']}（{message['from']}）"


def _open_message(email_id: str) -> None:
    """在下一轮页面执行前保存邮件并切换导航。"""

    st.session_state.selected_email_id = email_id
    st.session_state.navigation = "邮件详情"


def show_inbox() -> None:
    st.header("模拟收件箱")
    st.caption("所有邮件均为内置合成数据，不会连接真实邮箱。")
    messages = service.list_messages()
    for message in messages:
        with st.container(border=True):
            st.subheader(message["subject"])
            st.write(f"发件人：{message['from']}")
            st.write(message["body"])
            st.button(
                "查看并处理",
                key=f"open-{message['message_id']}",
                on_click=_open_message,
                args=(message["message_id"],),
            )


def show_detail() -> None:
    st.header("邮件详情")
    messages = service.list_messages()
    message_by_id = {item["message_id"]: item for item in messages}
    selected = st.session_state.get("selected_email_id", messages[0]["message_id"])
    ids = list(message_by_id)
    index = ids.index(selected) if selected in ids else 0
    email_id = st.selectbox(
        "选择模拟邮件",
        ids,
        index=index,
        format_func=lambda item: _message_label(message_by_id[item]),
    )
    message = message_by_id[email_id]
    st.write(f"**发件人：** {message['from']}")
    st.write(f"**主题：** {message['subject']}")
    st.write(message["body"])

    if st.button("启动 Agent 处理", type="primary"):
        result = service.start(email_id)
        st.session_state.last_thread_id = result["thread_id"]
        if result.get("__interrupt__"):
            st.success("处理已暂停，请前往“审批中心”。")
        else:
            st.success("邮件处理完成。")

    thread_id = st.session_state.get("last_thread_id")
    if thread_id:
        try:
            run = service.repository.get_run(thread_id)
        except KeyError:
            return
        state = run["state"]
        st.divider()
        st.write(f"**分类：** {state.get('classification', '—')}")
        st.write(f"**风险：** {state.get('risk_level', '—')}")
        if state.get("draft"):
            st.text_area("生成草稿", state["draft"], height=180, disabled=True)


def show_approvals() -> None:
    st.header("审批中心")
    tasks = service.repository.list_pending_approvals()
    if not tasks:
        st.info("当前没有待审批任务。")
        return
    for task in tasks:
        request = task["request"]
        payload = request["payload"]
        with st.container(border=True):
            st.write(f"**任务：** {task['task_id']}")
            st.write(f"**动作：** {request['action']}")
            st.write(f"**风险：** {request['risk_level']}")
            st.write(f"**原因：** {', '.join(request['reason_codes'])}")
            body = payload.get("body") or ""
            edited = st.text_area(
                "回复草稿（批准前可以修改）",
                body,
                height=180,
                key=f"draft-{task['thread_id']}",
                disabled=request["action"] != "send_email",
            )
            feedback = st.text_input(
                "反馈（可选）", key=f"feedback-{task['thread_id']}"
            )
            approve_col, reject_col = st.columns(2)
            if approve_col.button("批准", key=f"approve-{task['thread_id']}"):
                decision: dict[str, Any] = {
                    "decision": "approve",
                    "feedback": feedback or None,
                }
                if edited != body:
                    decision["edited_draft"] = edited
                result = service.resume(task["thread_id"], decision)
                if result["execution_result"]["executed"]:
                    st.success("审批完成，已执行模拟发送。")
                else:
                    st.info("审批完成；该任务只需人工处理，未执行发送。")
                st.rerun()
            if reject_col.button("拒绝", key=f"reject-{task['thread_id']}"):
                service.resume(
                    task["thread_id"],
                    {"decision": "reject", "feedback": feedback or None},
                )
                st.warning("审批已拒绝，未执行模拟发送。")
                st.rerun()


def show_memories() -> None:
    st.header("记忆")
    memories = service.repository.list_memories(account_id="account-mock")
    if memories:
        st.dataframe(memories, use_container_width=True, hide_index=True)
    else:
        st.info("当前没有记忆。")


def show_trace() -> None:
    st.header("执行轨迹")
    runs = service.repository.list_runs()
    if not runs:
        st.info("请先处理一封模拟邮件。")
        return
    run_by_id = {run["thread_id"]: run for run in runs}
    thread_id = st.selectbox("选择运行", list(run_by_id))
    run = run_by_id[thread_id]
    st.write(f"状态：{run['status']}")
    st.write(f"分类：{run['classification']}，风险：{run['risk_level']}")
    st.dataframe(run["state"].get("trace_events", []), use_container_width=True)
    with st.expander("查看完整结构化状态"):
        st.json(run["state"])


PAGES = {
    "模拟收件箱": show_inbox,
    "邮件详情": show_detail,
    "审批中心": show_approvals,
    "记忆": show_memories,
    "执行轨迹": show_trace,
}

st.sidebar.title("MemFlow Mail")
if "navigation" not in st.session_state:
    st.session_state.navigation = "模拟收件箱"
page = st.sidebar.radio("导航", list(PAGES), key="navigation")
PAGES[page]()
