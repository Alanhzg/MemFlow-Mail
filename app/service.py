"""阶段1应用服务。Stage 1 application service."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.graph import build_graph
from app.mock_data import MOCK_MEMORIES, initial_state
from app.persistence import SQLiteRepository
from app.providers import MailProvider, MockMailProvider
from app.schemas import ApprovalDecision


class MailWorkflowService:
    """协调 Provider、LangGraph 和 SQLite 业务仓库。"""

    def __init__(
        self,
        db_path: str | Path,
        provider: MailProvider | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.provider = provider or MockMailProvider()
        self.repository = SQLiteRepository(self.db_path)
        self._seed_demo_memory()

        # 阶段1使用同步 SqliteSaver，适合本地单用户 Streamlit。
        os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
        self._checkpoint_connection = sqlite3.connect(
            self.db_path, check_same_thread=False, timeout=10
        )
        self.checkpointer = SqliteSaver(self._checkpoint_connection)
        self.graph = build_graph(
            checkpointer=self.checkpointer,
            provider=self.provider,
            memory_reader=self.repository.list_memories,
            memory_writer=self.repository.create_candidate_memory,
        )

    def _seed_demo_memory(self) -> None:
        memory = MOCK_MEMORIES[0]
        self.repository.upsert_memory(
            memory_id=memory["memory_id"],
            user_id="user-demo",
            account_id=None,
            memory_type=memory["memory_type"],
            content=memory["content"],
            source_type="fixture",
            source_id=memory["source_id"],
            confidence=1.0,
            status="active",
        )

    def list_messages(self) -> list[dict[str, Any]]:
        return self.provider.fetch_messages()

    def start(
        self,
        email_id: str,
        *,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """启动邮件处理，并将暂停任务或完成结果写入 SQLite。"""

        email = self.provider.get_message(email_id)
        thread_id = thread_id or f"thread-{uuid4().hex}"
        config = {"configurable": {"thread_id": thread_id}}
        result = self.graph.invoke(initial_state(email, thread_id=thread_id), config)
        interrupts = result.get("__interrupt__", ())
        status = "pending_approval" if interrupts else "completed"
        self.repository.save_run(result, status)
        if interrupts:
            self.repository.save_pending_approval(thread_id, interrupts[0].value)
        return result

    def resume(
        self,
        thread_id: str,
        decision: dict[str, Any],
    ) -> dict[str, Any]:
        """校验审批结果，并从 SQLite 检查点恢复相同线程。"""

        task = self.repository.get_approval(thread_id)
        if task["status"] != "pending":
            raise ValueError("审批任务已经处理，不能重复恢复")
        validated = ApprovalDecision.model_validate(decision).model_dump()
        config = {"configurable": {"thread_id": thread_id}}
        result = self.graph.invoke(Command(resume=validated), config)
        self.repository.complete_approval(thread_id, validated)
        self.repository.save_run(result, "completed")
        return result

    def close(self) -> None:
        """关闭长期持有的 LangGraph SQLite 连接。"""

        self._checkpoint_connection.close()

    def __enter__(self) -> "MailWorkflowService":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

