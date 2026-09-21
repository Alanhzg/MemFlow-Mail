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

                CREATE TABLE IF NOT EXISTS mail_accounts (
                    account_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL UNIQUE,
                    email_address TEXT NOT NULL,
                    encrypted_authorization_code TEXT NOT NULL,
                    status TEXT NOT NULL,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mail_sync_states (
                    account_id TEXT PRIMARY KEY,
                    cursor TEXT,
                    uid_validity TEXT,
                    status TEXT NOT NULL,
                    last_error TEXT,
                    last_synced_at TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mail_messages (
                    account_id TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    internet_message_id TEXT,
                    message_json TEXT NOT NULL,
                    received_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, external_id)
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_mail_messages_internet_id
                ON mail_messages(account_id, internet_message_id)
                WHERE internet_message_id IS NOT NULL AND internet_message_id != '';
                """
            )

    def save_mail_account(
        self,
        *,
        account_id: str,
        provider: str,
        email_address: str,
        encrypted_authorization_code: str,
    ) -> None:
        """只保存授权码密文；同一阶段只允许一个 QQ 账户。"""

        now = _now()
        with self._connect() as connection:
            previous = connection.execute(
                "SELECT account_id FROM mail_accounts WHERE provider=?", (provider,)
            ).fetchone()
            if previous is not None and previous["account_id"] != account_id:
                connection.execute(
                    "DELETE FROM mail_messages WHERE account_id=?",
                    (previous["account_id"],),
                )
                connection.execute(
                    "DELETE FROM mail_sync_states WHERE account_id=?",
                    (previous["account_id"],),
                )
            connection.execute("DELETE FROM mail_accounts WHERE provider=?", (provider,))
            connection.execute(
                """
                INSERT INTO mail_accounts (
                    account_id, provider, email_address,
                    encrypted_authorization_code, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'connected', ?, ?)
                """,
                (
                    account_id,
                    provider,
                    email_address,
                    encrypted_authorization_code,
                    now,
                    now,
                ),
            )
            connection.execute(
                """
                INSERT INTO mail_sync_states (account_id, status, updated_at)
                VALUES (?, 'idle', ?)
                ON CONFLICT(account_id) DO NOTHING
                """,
                (account_id, now),
            )

    def get_mail_account(self, provider: str = "qq") -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM mail_accounts WHERE provider=?", (provider,)
            ).fetchone()
        return dict(row) if row else None

    def delete_mail_account(self, account_id: str) -> None:
        """解绑时删除账户、密文、同步游标和本地邮件副本。"""

        with self._connect() as connection:
            connection.execute("DELETE FROM mail_messages WHERE account_id=?", (account_id,))
            connection.execute("DELETE FROM mail_sync_states WHERE account_id=?", (account_id,))
            connection.execute("DELETE FROM mail_accounts WHERE account_id=?", (account_id,))

    def save_sync_result(
        self,
        account_id: str,
        *,
        status: str,
        cursor: str | None = None,
        uid_validity: str | None = None,
        error: str | None = None,
    ) -> None:
        now = _now()
        last_synced_at = now if status == "success" else None
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO mail_sync_states (
                    account_id, cursor, uid_validity, status, last_error,
                    last_synced_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    cursor=COALESCE(excluded.cursor, mail_sync_states.cursor),
                    uid_validity=COALESCE(excluded.uid_validity, mail_sync_states.uid_validity),
                    status=excluded.status,
                    last_error=excluded.last_error,
                    last_synced_at=COALESCE(excluded.last_synced_at, mail_sync_states.last_synced_at),
                    updated_at=excluded.updated_at
                """,
                (
                    account_id,
                    cursor,
                    uid_validity,
                    status,
                    error,
                    last_synced_at,
                    now,
                ),
            )
            connection.execute(
                "UPDATE mail_accounts SET status=?, last_error=?, updated_at=? WHERE account_id=?",
                ("connected" if status == "success" else "error", error, now, account_id),
            )

    def get_sync_state(self, account_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM mail_sync_states WHERE account_id=?", (account_id,)
            ).fetchone()
        return dict(row) if row else None

    def upsert_mail_messages(self, messages: list[dict[str, Any]]) -> int:
        """按账户和外部 ID 去重保存邮件，返回本批新增数量。"""

        inserted = 0
        now = _now()
        with self._connect() as connection:
            for message in messages:
                existed = connection.execute(
                    """
                    SELECT account_id, external_id FROM mail_messages
                    WHERE account_id=? AND (
                        external_id=? OR (
                            internet_message_id IS NOT NULL
                            AND internet_message_id != ''
                            AND internet_message_id=?
                        )
                    )
                    """,
                    (
                        message["account_id"],
                        message["external_id"],
                        message.get("internet_message_id"),
                    ),
                ).fetchone()
                if existed is None:
                    connection.execute(
                        """
                        INSERT INTO mail_messages (
                            account_id, external_id, internet_message_id, message_json,
                            received_at, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            message["account_id"],
                            message["external_id"],
                            message.get("internet_message_id"),
                            json.dumps(message, ensure_ascii=False),
                            message.get("received_at"),
                            now,
                            now,
                        ),
                    )
                    inserted += 1
                else:
                    # Message-ID 相同但 UID 改变时仍更新原记录，不产生重复邮件。
                    persisted = dict(message)
                    persisted["external_id"] = existed["external_id"]
                    persisted["message_id"] = existed["external_id"]
                    connection.execute(
                        """
                        UPDATE mail_messages
                        SET message_json=?, received_at=?, updated_at=?
                        WHERE account_id=? AND external_id=?
                        """,
                        (
                            json.dumps(persisted, ensure_ascii=False),
                            message.get("received_at"),
                            now,
                            existed["account_id"],
                            existed["external_id"],
                        ),
                    )
        return inserted

    def list_mail_messages(self, account_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT message_json FROM mail_messages
                WHERE account_id=?
                ORDER BY COALESCE(received_at, created_at) DESC
                """,
                (account_id,),
            ).fetchall()
        return [json.loads(row["message_json"]) for row in rows]

    def get_mail_message(self, external_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT message_json FROM mail_messages WHERE external_id=?",
                (external_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到已同步邮件：{external_id}")
        return json.loads(row["message_json"])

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
