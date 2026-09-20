"""阶段1业务数据仓库。Stage 1 SQLite business repository."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5


def _now() -> str:
    """数据库统一保存带时区的 UTC 时间。"""

    return datetime.now(timezone.utc).isoformat()


class SQLiteRepository:
    """保存运行、审批和候选记忆，不保存任何凭据。"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_runs (
                    thread_id TEXT PRIMARY KEY,
                    email_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    classification TEXT,
                    risk_level TEXT,
                    draft TEXT,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approval_tasks (
                    task_id TEXT PRIMARY KEY,
                    thread_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    decision_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    memory_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    account_id TEXT,
                    memory_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL UNIQUE,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def save_run(self, state: dict[str, Any], status: str) -> None:
        """新增或更新一次 Agent 运行的可展示状态。"""

        now = _now()
        safe_state = {key: value for key, value in state.items() if key != "__interrupt__"}
        values = (
            state["thread_id"],
            state["email"]["message_id"],
            status,
            state.get("classification"),
            state.get("risk_level"),
            state.get("draft"),
            json.dumps(safe_state, ensure_ascii=False),
            now,
            now,
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_runs (
                    thread_id, email_id, status, classification, risk_level,
                    draft, state_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    status=excluded.status,
                    classification=excluded.classification,
                    risk_level=excluded.risk_level,
                    draft=excluded.draft,
                    state_json=excluded.state_json,
                    updated_at=excluded.updated_at
                """,
                values,
            )

    def save_pending_approval(
        self, thread_id: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        now = _now()
        task_id = f"approval-{thread_id}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO approval_tasks (
                    task_id, thread_id, status, request_json, created_at, updated_at
                ) VALUES (?, ?, 'pending', ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    request_json=excluded.request_json,
                    updated_at=excluded.updated_at
                """,
                (task_id, thread_id, json.dumps(request, ensure_ascii=False), now, now),
            )
        return self.get_approval(thread_id)

    def complete_approval(self, thread_id: str, decision: dict[str, Any]) -> None:
        status = "approved" if decision["decision"] == "approve" else "rejected"
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE approval_tasks
                SET status=?, decision_json=?, updated_at=?
                WHERE thread_id=? AND status='pending'
                """,
                (status, json.dumps(decision, ensure_ascii=False), _now(), thread_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("审批任务不存在或已经处理")

    def get_approval(self, thread_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM approval_tasks WHERE thread_id=?", (thread_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到审批任务：{thread_id}")
        return self._approval_row(row)

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM approval_tasks WHERE status='pending' ORDER BY created_at"
            ).fetchall()
        return [self._approval_row(row) for row in rows]

    @staticmethod
    def _approval_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["request"] = json.loads(item.pop("request_json"))
        decision_json = item.pop("decision_json")
        item["decision"] = json.loads(decision_json) if decision_json else None
        return item

    def list_runs(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_runs ORDER BY updated_at DESC"
            ).fetchall()
        return [self._run_row(row) for row in rows]

    def get_run(self, thread_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM agent_runs WHERE thread_id=?", (thread_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到运行记录：{thread_id}")
        return self._run_row(row)

    @staticmethod
    def _run_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["state"] = json.loads(item.pop("state_json"))
        return item

    def upsert_memory(
        self,
        *,
        memory_id: str,
        user_id: str,
        account_id: str | None,
        memory_type: str,
        content: str,
        source_type: str,
        source_id: str,
        confidence: float,
        status: str,
    ) -> None:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO memories (
                    memory_id, user_id, account_id, memory_type, content,
                    source_type, source_id, confidence, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    content=excluded.content,
                    confidence=excluded.confidence,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (
                    memory_id, user_id, account_id, memory_type, content,
                    source_type, source_id, confidence, status, now, now,
                ),
            )

    def create_candidate_memory(self, state: dict[str, Any]) -> None:
        approval = state.get("approval", {})
        feedback = approval.get("feedback")
        edited_draft = approval.get("edited_draft")
        if not feedback and not edited_draft:
            return
        content = feedback or f"用户修改后的回复示例：{edited_draft}"
        source_id = f"approval:{state['thread_id']}"
        memory_id = f"mem-{uuid5(NAMESPACE_URL, source_id).hex[:12]}"
        self.upsert_memory(
            memory_id=memory_id,
            user_id=state["user_id"],
            account_id=state.get("account_id"),
            memory_type="semantic",
            content=content,
            source_type="approval_feedback",
            source_id=source_id,
            confidence=0.4,
            status="candidate",
        )

    def list_memories(
        self, user_id: str = "user-demo", account_id: str | None = None
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM memories WHERE user_id=? AND status != 'deleted'"
        params: list[Any] = [user_id]
        if account_id is not None:
            query += " AND (account_id=? OR account_id IS NULL)"
            params.append(account_id)
        query += " ORDER BY created_at"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

