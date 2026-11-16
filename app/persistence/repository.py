"""阶段1业务数据仓库。Stage 1 SQLite business repository."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.settings import DEFAULT_MEMORY_MIN_SCORE


def _now() -> str:
    """数据库统一保存带时区的 UTC 时间。"""

    return datetime.now(UTC).isoformat()


def _topic_terms(text: str) -> set[str]:
    """提取用于明显主题重叠判断的英文词和中文双字词。"""

    normalized = text.lower()
    terms = {
        item
        for item in re.findall(r"[a-z0-9@.]+", normalized)
        if len(item) >= 3
    }
    ignored = {"邮件", "回复", "处理", "确认", "用户", "系统", "收到", "来自", "需要"}
    for chunk in re.findall(r"[一-鿿]+", normalized):
        terms.update(
            chunk[index : index + 2]
            for index in range(len(chunk) - 1)
            if chunk[index : index + 2] not in ignored
        )
    return terms


def _infer_rule_code(memory_type: str, content: str) -> str | None:
    """把当前支持的自然语言安全规则映射为稳定规则码。"""

    if memory_type != "procedural":
        return None
    normalized = content.lower()
    sensitive = (
        "付款", "收款", "合同", "账号", "转账",
        "payment", "invoice", "contract", "bank account", "transfer",
    )
    review = ("人工", "确认", "禁止", "审批", "review", "confirm", "never")
    if any(word in normalized for word in sensitive) and any(
        word in normalized for word in review
    ):
        return "SENSITIVE_ACTION_REQUIRES_REVIEW"
    return None


class SQLiteRepository:
    """保存运行、审批和候选记忆，不保存任何凭据。"""

    def __init__(
        self, db_path: str | Path, *, memory_min_score: float = DEFAULT_MEMORY_MIN_SCORE
    ) -> None:
        self.db_path = Path(db_path)
        self.memory_min_score = memory_min_score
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

                CREATE TABLE IF NOT EXISTS calendar_approval_tasks (
                    task_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL UNIQUE,
                    source_thread_id TEXT,
                    action TEXT NOT NULL,
                    event_id TEXT,
                    status TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    decision_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS calendar_events (
                    event_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    event_json TEXT NOT NULL,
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

                CREATE TABLE IF NOT EXISTS send_receipts (
                    idempotency_key TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            account_columns = {row["name"] for row in connection.execute("PRAGMA table_info(mail_accounts)").fetchall()}
            if "is_active" not in account_columns:
                connection.execute("ALTER TABLE mail_accounts ADD COLUMN is_active INTEGER NOT NULL DEFAULT 0")
            connection.execute("UPDATE mail_accounts SET is_active=0 WHERE provider='gmail'")
            if connection.execute("SELECT 1 FROM mail_accounts WHERE is_active=1 LIMIT 1").fetchone() is None:
                latest_account = connection.execute("SELECT account_id FROM mail_accounts WHERE provider IN ('qq', '163', '126', 'yeah') ORDER BY updated_at DESC LIMIT 1").fetchone()
                if latest_account is not None:
                    connection.execute("UPDATE mail_accounts SET is_active=1 WHERE account_id=?", (latest_account["account_id"],))
            self._upgrade_memory_schema(connection)
            self._recover_stale_claims(connection)

    @staticmethod
    def _recover_stale_claims(connection: sqlite3.Connection) -> None:
        """回收上次进程中断时残留的审批占用。

        本应用按单进程运行，启动时仍处于 processing 的审批任务必然是上次
        进程退出或崩溃时未完成的占用，直接恢复为 pending 让用户重新决定。
        """

        now = _now()
        for table in ("approval_tasks", "calendar_approval_tasks"):
            connection.execute(
                f"UPDATE {table} SET status='pending', updated_at=? WHERE status='processing'",
                (now,),
            )

    @staticmethod
    def _upgrade_memory_schema(connection: sqlite3.Connection) -> None:
        """为旧数据库增量补齐阶段3字段，并清除未使用的全文索引。"""

        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(memories)").fetchall()
        }
        additions = {
            "structured_value": "TEXT NOT NULL DEFAULT '{}'",
            "fingerprint": "TEXT",
            "importance": "REAL NOT NULL DEFAULT 0.5",
            "valid_from": "TEXT",
            "valid_to": "TEXT",
            "version": "INTEGER NOT NULL DEFAULT 1",
            "evidence_count": "INTEGER NOT NULL DEFAULT 1",
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE memories ADD COLUMN {name} {definition}"
                )
        connection.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_memories_scope
            ON memories(user_id, account_id, memory_type, status);

            CREATE UNIQUE INDEX IF NOT EXISTS idx_memories_fingerprint
            ON memories(user_id, account_id, memory_type, fingerprint)
            WHERE fingerprint IS NOT NULL AND fingerprint != '';

            """
        )
        connection.execute("DROP TABLE IF EXISTS memories_fts")

    # --- 发信回执：跨进程、跨重启的幂等记录 ---

    def get_send_receipt(self, idempotency_key: str) -> dict[str, Any] | None:
        """读取发信回执；不存在时返回 ``None``。"""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM send_receipts WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return dict(row) if row is not None else None

    def reserve_send(self, idempotency_key: str, account_id: str) -> bool:
        """在发送前抢占这次发送，返回是否抢到。

        先写 ``in_progress`` 再发信，进程中途崩溃也会留下痕迹；若先发信
        再记录，崩溃窗口内重试就会重复发送。``INSERT OR IGNORE`` 让并发
        调用只有一个能插入成功。
        """

        now = _now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO send_receipts (
                    idempotency_key, account_id, status, created_at, updated_at
                ) VALUES (?, ?, 'in_progress', ?, ?)
                """,
                (idempotency_key, account_id, now, now),
            )
            return cursor.rowcount == 1

    def mark_send_sent(self, idempotency_key: str, result: dict[str, Any]) -> None:
        """记录发信成功及其回执，供重试时直接复用。"""

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE send_receipts
                SET status='sent', result_json=?, error=NULL, updated_at=?
                WHERE idempotency_key=?
                """,
                (json.dumps(result, ensure_ascii=False), _now(), idempotency_key),
            )

    def mark_send_failed(self, idempotency_key: str, error: str) -> None:
        """记录一次「确定没有发出去」的失败，允许之后重试。"""

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE send_receipts
                SET status='failed', error=?, updated_at=?
                WHERE idempotency_key=? AND status='in_progress'
                """,
                (error, _now(), idempotency_key),
            )

    def reopen_failed_send(self, idempotency_key: str) -> bool:
        """把一次确定的失败重新标记为进行中，返回是否成功转到该状态。"""

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE send_receipts
                SET status='in_progress', error=NULL, updated_at=?
                WHERE idempotency_key=? AND status='failed'
                """,
                (_now(), idempotency_key),
            )
            return cursor.rowcount == 1

    def purge_send_receipts(self, *, keep_days: int = 90) -> int:
        """清理过期回执，避免这张表随时间无限增长。"""

        cutoff = (
            datetime.now(UTC) - timedelta(days=keep_days)
        ).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM send_receipts WHERE status='sent' AND updated_at < ?",
                (cutoff,),
            )
            return cursor.rowcount

    def save_mail_account(
        self,
        *,
        account_id: str,
        provider: str,
        email_address: str,
        encrypted_authorization_code: str,
    ) -> None:
        """保存本地加密授权码，并将新连接设为当前邮箱。"""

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
            connection.execute("UPDATE mail_accounts SET is_active=0 WHERE is_active=1")
            connection.execute("DELETE FROM mail_accounts WHERE provider=?", (provider,))
            connection.execute(
                """
                INSERT INTO mail_accounts (
                    account_id, provider, email_address,
                    encrypted_authorization_code, is_active, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 1, 'connected', ?, ?)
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

    def get_mail_account(self, provider: str | None = None) -> dict[str, Any] | None:
        with self._connect() as connection:
            if provider is None:
                row = connection.execute("SELECT * FROM mail_accounts WHERE is_active=1 LIMIT 1").fetchone()
            else:
                row = connection.execute("SELECT * FROM mail_accounts WHERE provider=?", (provider,)).fetchone()
        return dict(row) if row else None

    def get_mail_account_by_id(self, account_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM mail_accounts WHERE account_id=?", (account_id,)).fetchone()
        return dict(row) if row else None

    def list_mail_accounts(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT account_id, provider, email_address, status, last_error, is_active FROM mail_accounts WHERE provider IN ('qq', '163', '126', 'yeah') ORDER BY is_active DESC, updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def activate_mail_account(self, account_id: str) -> bool:
        with self._connect() as connection:
            exists = connection.execute("SELECT 1 FROM mail_accounts WHERE account_id=? AND provider IN ('qq', '163', '126', 'yeah')", (account_id,)).fetchone()
            if exists is None:
                return False
            connection.execute("UPDATE mail_accounts SET is_active=0")
            connection.execute("UPDATE mail_accounts SET is_active=1 WHERE account_id=?", (account_id,))
        return True

    def delete_mail_account(self, account_id: str) -> None:
        """解绑时删除账户、密文、同步游标和本地邮件副本。"""

        with self._connect() as connection:
            connection.execute("DELETE FROM mail_messages WHERE account_id=?", (account_id,))
            connection.execute("DELETE FROM mail_sync_states WHERE account_id=?", (account_id,))
            connection.execute("DELETE FROM mail_accounts WHERE account_id=?", (account_id,))
            if connection.execute("SELECT 1 FROM mail_accounts WHERE is_active=1 LIMIT 1").fetchone() is None:
                connection.execute("UPDATE mail_accounts SET is_active=1 WHERE account_id=(SELECT account_id FROM mail_accounts WHERE provider IN ('qq', '163', '126', 'yeah') ORDER BY updated_at DESC LIMIT 1)")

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

    def list_mail_messages(
        self,
        account_id: str,
        *,
        query: str = "",
        offset: int = 0,
        limit: int = 20,
    ) -> dict[str, Any]:
        """分页检索邮件主题和发件人，避免一次读取并返回整个邮箱。"""

        where = "account_id=?"
        parameters: list[Any] = [account_id]
        normalized_query = query.strip().lower()
        if normalized_query:
            where += """
                AND (
                    LOWER(COALESCE(json_extract(message_json, '$.subject'), '')) LIKE ?
                    OR LOWER(COALESCE(json_extract(message_json, '$.from'), '')) LIKE ?
                    OR LOWER(COALESCE(json_extract(message_json, '$.from_name'), '')) LIKE ?
                )
            """
            pattern = f"%{normalized_query}%"
            parameters.extend([pattern, pattern, pattern])

        with self._connect() as connection:
            total = connection.execute(
                f"SELECT COUNT(*) FROM mail_messages WHERE {where}", parameters
            ).fetchone()[0]
            rows = connection.execute(
                f"""
                SELECT message_json FROM mail_messages
                WHERE {where}
                ORDER BY COALESCE(received_at, created_at) DESC
                LIMIT ? OFFSET ?
                """,
                [*parameters, limit, offset],
            ).fetchall()
        items = [json.loads(row["message_json"]) for row in rows]
        # Keep large historical messages from inflating every inbox response.
        max_list_body_chars = 8_000
        for item in items:
            body = item.get("body")
            if isinstance(body, str) and len(body) > max_list_body_chars:
                item["body"] = (
                    body[:max_list_body_chars].rstrip()
                    + "\n\n[正文较长，收件箱仅加载前 8,000 个字符]"
                )
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(items) < total,
        }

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
        self._upsert_session_memory(state, status)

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

    def claim_approval(self, thread_id: str) -> bool:
        """原子占用一条待审批任务，返回是否为本次调用抢到。

        状态迁移 pending -> processing 由单条 UPDATE 完成，并发调用时
        只有一个能得到 rowcount=1，其余立刻失败，不会重复执行外部动作。
        """

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE approval_tasks
                SET status='processing', updated_at=?
                WHERE thread_id=? AND status='pending'
                """,
                (_now(), thread_id),
            )
            return cursor.rowcount == 1

    def release_approval(self, thread_id: str) -> None:
        """执行失败时把占用退回 pending，允许用户重试。"""

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE approval_tasks
                SET status='pending', updated_at=?
                WHERE thread_id=? AND status='processing'
                """,
                (_now(), thread_id),
            )

    def complete_approval(self, thread_id: str, decision: dict[str, Any]) -> None:
        status = "approved" if decision["decision"] == "approve" else "rejected"
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE approval_tasks
                SET status=?, decision_json=?, updated_at=?
                WHERE thread_id=? AND status IN ('pending', 'processing')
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

    def save_calendar_approval(
        self,
        *,
        action: str,
        event: dict[str, Any],
        event_id: str | None = None,
        source_thread_id: str | None = None,
    ) -> dict[str, Any]:
        """保存必须由用户决定的日历写操作。"""

        if action not in {"create", "update", "delete"}:
            raise ValueError("不支持的日历操作")
        now = _now()
        source_id = (
            f"thread:{source_thread_id}:calendar"
            if source_thread_id
            else f"user:{uuid5(NAMESPACE_URL, f'{action}:{event_id}:{event}:{now}').hex}"
        )
        task_id = f"calendar-{uuid5(NAMESPACE_URL, source_id).hex[:16]}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO calendar_approval_tasks (
                    task_id, source_id, source_thread_id, action, event_id,
                    status, event_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    action=excluded.action,
                    event_id=excluded.event_id,
                    event_json=excluded.event_json,
                    updated_at=excluded.updated_at
                """,
                (
                    task_id,
                    source_id,
                    source_thread_id,
                    action,
                    event_id,
                    json.dumps(event, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        return self.get_calendar_approval(task_id)

    def get_calendar_approval(self, task_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM calendar_approval_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到日程审批：{task_id}")
        item = dict(row)
        item["event"] = json.loads(item.pop("event_json"))
        decision_json = item.pop("decision_json")
        item["decision"] = json.loads(decision_json) if decision_json else None
        return item

    def list_calendar_approvals(self, *, status: str = "pending") -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT task_id FROM calendar_approval_tasks
                WHERE status=? ORDER BY created_at
                """,
                (status,),
            ).fetchall()
        return [self.get_calendar_approval(row["task_id"]) for row in rows]

    def count_pending_approvals(self, account_id: str) -> int:
        """统计某个账户的待审批邮件数量。

        侧边栏徽标只需要数字，直接 JOIN 运行记录在 SQL 里过滤账户，
        不必把每条审批请求（含原邮件正文）都读出来再逐条判断。
        """

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) FROM approval_tasks AS a
                JOIN agent_runs AS r ON r.thread_id = a.thread_id
                WHERE a.status='pending'
                  AND json_extract(r.state_json, '$.account_id')=?
                """,
                (account_id,),
            ).fetchone()
        return int(row[0])

    def count_pending_calendar_approvals(self) -> int:
        """统计待审批的日程操作数量。"""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM calendar_approval_tasks WHERE status='pending'"
            ).fetchone()
        return int(row[0])

    def claim_calendar_approval(self, task_id: str) -> bool:
        """原子占用一条待审批日程操作，避免并发创建重复事件。"""

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE calendar_approval_tasks
                SET status='processing', updated_at=?
                WHERE task_id=? AND status='pending'
                """,
                (_now(), task_id),
            )
            return cursor.rowcount == 1

    def release_calendar_approval(self, task_id: str) -> None:
        """冲突或写入失败时退回 pending，让用户调整后重试。"""

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE calendar_approval_tasks
                SET status='pending', updated_at=?
                WHERE task_id=? AND status='processing'
                """,
                (_now(), task_id),
            )

    def complete_calendar_approval(
        self, task_id: str, decision: dict[str, Any]
    ) -> None:
        status = "approved" if decision["decision"] == "approve" else "rejected"
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE calendar_approval_tasks
                SET status=?, decision_json=?, updated_at=?
                WHERE task_id=? AND status IN ('pending', 'processing')
                """,
                (status, json.dumps(decision, ensure_ascii=False), _now(), task_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("日程审批不存在或已经处理")

    def save_calendar_event(self, event: dict[str, Any]) -> dict[str, Any]:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO calendar_events (
                    event_id, provider, event_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    provider=excluded.provider,
                    event_json=excluded.event_json,
                    updated_at=excluded.updated_at
                """,
                (
                    event["event_id"],
                    event.get("provider", "unknown"),
                    json.dumps(event, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        return event

    def list_calendar_events(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT event_json FROM calendar_events ORDER BY updated_at"
            ).fetchall()
        return [json.loads(row["event_json"]) for row in rows]

    def get_calendar_event(self, event_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT event_json FROM calendar_events WHERE event_id=?", (event_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到日程：{event_id}")
        return json.loads(row["event_json"])

    def delete_calendar_event(self, event_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM calendar_events WHERE event_id=?", (event_id,)
            )

    @staticmethod
    def _approval_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["request"] = json.loads(item.pop("request_json"))
        decision_json = item.pop("decision_json")
        item["decision"] = json.loads(decision_json) if decision_json else None
        return item

    def _query_runs(
        self, *, offset: int, limit: int | None, include_state: bool = True
    ) -> dict[str, Any]:
        """按更新时间倒序读取运行记录，`limit=None` 表示读全部。

        `include_state=False` 时只返回摘要，并额外给出邮件主题，用于列表页：
        完整状态里的检索记忆和正文约占快照的七成，没必要在列表里重复传输。
        """

        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0]
            sql = "SELECT * FROM agent_runs ORDER BY updated_at DESC"
            parameters: list[Any] = []
            if limit is not None:
                sql += " LIMIT ? OFFSET ?"
                parameters = [limit, offset]
            rows = connection.execute(sql, parameters).fetchall()
        items = [
            self._run_row(row, include_state=include_state) for row in rows
        ]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit if limit is not None else total,
            "has_more": offset + len(items) < total,
        }

    def list_runs(self) -> list[dict[str, Any]]:
        """读取全部运行记录，供内部流程与测试使用。

        HTTP 层必须改用 :meth:`list_runs_page`，避免运行记录增多后
        每次请求都返回全部状态快照。
        """

        return self._query_runs(offset=0, limit=None)["items"]

    def list_runs_page(self, *, offset: int = 0, limit: int = 20) -> dict[str, Any]:
        """分页读取运行记录摘要，返回 `{items, total, offset, limit, has_more}`。

        摘要不含完整状态快照，需要时用 :meth:`get_run` 单独取一条。
        """

        return self._query_runs(offset=offset, limit=limit, include_state=False)

    def find_latest_run(
        self,
        *,
        account_id: str,
        email_id: str,
        statuses: set[str] | None = None,
    ) -> dict[str, Any] | None:
        """按账户和邮件查找最近运行，兼容尚无 account_id 列的旧数据库。"""

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_runs WHERE email_id=? ORDER BY updated_at DESC",
                (email_id,),
            ).fetchall()
        for row in rows:
            run = self._run_row(row)
            if run["state"].get("account_id") != account_id:
                continue
            if statuses is None or run["status"] in statuses:
                return run
        return None

    def get_run(self, thread_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM agent_runs WHERE thread_id=?", (thread_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到运行记录：{thread_id}")
        return self._run_row(row)

    @staticmethod
    def _run_row(row: sqlite3.Row, *, include_state: bool = True) -> dict[str, Any]:
        item = dict(row)
        state = json.loads(item.pop("state_json"))
        if include_state:
            item["state"] = state
            return item
        email = state.get("email") or {}
        tasks = state.get("detected_tasks") or []
        item["email_subject"] = email.get("subject")
        item["email_from"] = email.get("from")
        item["detected_task_count"] = len(tasks)
        item["due_task_count"] = sum(1 for task in tasks if task.get("due_text"))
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
        structured_value: dict[str, Any] | None = None,
        fingerprint: str | None = None,
        importance: float = 0.5,
        valid_from: str | None = None,
        valid_to: str | None = None,
        version: int = 1,
        evidence_count: int = 1,
    ) -> dict[str, Any]:
        """新增或更新一条带来源、版本和结构化值的记忆。"""

        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO memories (
                    memory_id, user_id, account_id, memory_type, content,
                    source_type, source_id, confidence, status, created_at, updated_at,
                    structured_value, fingerprint, importance, valid_from, valid_to,
                    version, evidence_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    account_id=excluded.account_id,
                    memory_type=excluded.memory_type,
                    content=excluded.content,
                    confidence=excluded.confidence,
                    status=excluded.status,
                    structured_value=excluded.structured_value,
                    fingerprint=excluded.fingerprint,
                    importance=excluded.importance,
                    valid_from=excluded.valid_from,
                    valid_to=excluded.valid_to,
                    version=excluded.version,
                    evidence_count=excluded.evidence_count,
                    updated_at=excluded.updated_at
                """,
                (
                    memory_id, user_id, account_id, memory_type, content,
                    source_type, source_id, confidence, status, now, now,
                    json.dumps(structured_value or {}, ensure_ascii=False),
                    fingerprint, importance, valid_from or now, valid_to,
                    version, evidence_count,
                ),
            )
            row = connection.execute(
                "SELECT * FROM memories WHERE source_id=?", (source_id,)
            ).fetchone()
            assert row is not None
            memory_id = row["memory_id"]
        return self.get_memory(memory_id)

    def _upsert_session_memory(self, state: dict[str, Any], run_status: str) -> None:
        """保存运行审计摘要；session 记录不会参与记忆检索或决策。"""

        thread_id = state["thread_id"]
        source_id = f"run:{thread_id}"
        self.upsert_memory(
            memory_id=f"mem-{uuid5(NAMESPACE_URL, source_id).hex[:12]}",
            user_id=state["user_id"],
            account_id=state.get("account_id"),
            memory_type="session",
            content=f"邮件线程：{state['email'].get('subject', '(无主题)')}",
            structured_value={
                "thread_id": thread_id,
                "email_id": state["email"].get("message_id"),
                "contact": state["email"].get("from"),
                "classification": state.get("classification"),
                "risk_level": state.get("risk_level"),
                "run_status": run_status,
            },
            source_type="agent_run",
            source_id=source_id,
            confidence=1.0,
            importance=0.4,
            status="active" if run_status == "pending_approval" else "archived",
            valid_to=None if run_status == "pending_approval" else _now(),
        )

    @staticmethod
    def _memory_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["structured_value"] = json.loads(item.get("structured_value") or "{}")
        return item

    def get_memory(self, memory_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM memories WHERE memory_id=?", (memory_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"未找到记忆：{memory_id}")
        return self._memory_row(row)

    def create_candidate_memory(self, state: dict[str, Any]) -> None:
        """把审批结果写成情景记忆，并将修改或反馈累积为候选语义记忆。"""

        approval = state.get("approval", {})
        if not approval:
            return
        thread_id = state["thread_id"]
        email = state["email"]
        contact = email.get("from")
        episode_source = f"approval:{thread_id}:episode"
        self.upsert_memory(
            memory_id=f"mem-{uuid5(NAMESPACE_URL, episode_source).hex[:12]}",
            user_id=state["user_id"],
            account_id=state.get("account_id"),
            memory_type="episodic",
            content=(
                f"处理来自 {email.get('from_name') or contact or '未知联系人'} 的"
                f"“{email.get('subject', '(无主题)')}”：{approval['decision']}"
            ),
            structured_value={
                "thread_id": thread_id,
                "contact": contact,
                "contact_name": email.get("from_name"),
                "subject": email.get("subject"),
                "classification": state.get("classification"),
                "decision": approval["decision"],
                "draft": state.get("draft"),
                "feedback": approval.get("feedback"),
            },
            source_type="approval",
            source_id=episode_source,
            confidence=1.0,
            importance=0.65,
            status="active",
        )
        feedback = approval.get("feedback")
        edited_draft = approval.get("edited_draft")
        if not feedback and not edited_draft:
            return
        content = (
            f"回复 {email.get('from_name') or contact or '该联系人'} 时：{feedback}"
            if feedback
            else f"用户修改后的回复示例：{edited_draft}"
        )
        normalized = re.sub(r"\s+", " ", content.strip().lower())
        fingerprint = uuid5(NAMESPACE_URL, normalized).hex
        with self._connect() as connection:
            existing = connection.execute(
                """
                SELECT * FROM memories
                WHERE user_id=? AND account_id IS ? AND memory_type='semantic'
                  AND fingerprint=? AND status != 'deleted'
                """,
                (state["user_id"], state.get("account_id"), fingerprint),
            ).fetchone()
        if existing is not None:
            item = self._memory_row(existing)
            structured = item["structured_value"]
            sources = list(structured.get("source_thread_ids", []))
            if thread_id not in sources:
                sources.append(thread_id)
            structured["source_thread_ids"] = sources
            self.upsert_memory(
                memory_id=item["memory_id"],
                user_id=item["user_id"],
                account_id=item["account_id"],
                memory_type="semantic",
                content=content,
                structured_value=structured,
                fingerprint=fingerprint,
                source_type=item["source_type"],
                source_id=item["source_id"],
                confidence=min(0.95, float(item["confidence"]) + 0.15),
                importance=min(1.0, float(item["importance"]) + 0.05),
                status="candidate",
                version=int(item["version"]) + 1,
                evidence_count=int(item["evidence_count"]) + 1,
            )
            return
        source_id = f"approval:{thread_id}:preference"
        memory_id = f"mem-{uuid5(NAMESPACE_URL, source_id).hex[:12]}"
        self.upsert_memory(
            memory_id=memory_id,
            user_id=state["user_id"],
            account_id=state.get("account_id"),
            memory_type="semantic",
            content=content,
            structured_value={
                "contact": contact,
                "contact_name": email.get("from_name"),
                "source_thread_ids": [thread_id],
            },
            fingerprint=fingerprint,
            source_type="approval_feedback",
            source_id=source_id,
            confidence=0.4,
            importance=0.55,
            status="candidate",
        )

    def _query_memories(
        self,
        *,
        user_id: str,
        account_id: str | None,
        memory_type: str | None,
        status: str | None,
        offset: int,
        limit: int | None,
    ) -> dict[str, Any]:
        """按更新时间倒序检索记忆，`limit=None` 表示读全部。"""

        where = "user_id=? AND status != 'deleted'"
        params: list[Any] = [user_id]
        if account_id is not None:
            where += " AND (account_id=? OR account_id IS NULL)"
            params.append(account_id)
        if memory_type:
            where += " AND memory_type=?"
            params.append(memory_type)
        if status:
            where += " AND status=?"
            params.append(status)

        with self._connect() as connection:
            total = connection.execute(
                f"SELECT COUNT(*) FROM memories WHERE {where}", params
            ).fetchone()[0]
            sql = f"SELECT * FROM memories WHERE {where} ORDER BY updated_at DESC"
            page_params = list(params)
            if limit is not None:
                sql += " LIMIT ? OFFSET ?"
                page_params.extend([limit, offset])
            rows = connection.execute(sql, page_params).fetchall()
        items = [self._memory_row(row) for row in rows]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit if limit is not None else total,
            "has_more": offset + len(items) < total,
        }

    def list_memories(
        self,
        user_id: str = "user-demo",
        account_id: str | None = None,
        *,
        memory_type: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """读取全部可见记忆，供内部流程与测试使用。

        HTTP 层必须改用 :meth:`list_memories_page`。
        """

        return self._query_memories(
            user_id=user_id,
            account_id=account_id,
            memory_type=memory_type,
            status=status,
            offset=0,
            limit=None,
        )["items"]

    def list_memories_page(
        self,
        user_id: str = "user-demo",
        account_id: str | None = None,
        *,
        memory_type: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        """分页读取记忆，返回 `{items, total, offset, limit, has_more}`。"""

        return self._query_memories(
            user_id=user_id,
            account_id=account_id,
            memory_type=memory_type,
            status=status,
            offset=offset,
            limit=limit,
        )

    def search_memories(
        self,
        *,
        user_id: str,
        account_id: str | None,
        contact: str | None,
        query_text: str,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        """返回强相关偏好/案例和单独分组的 active 程序规则。

        联系人或主题相符且达到配置门槛的记忆才属于强相关。
        用户明确创建的通用偏好单独分组；candidate 和 session 不参与正式决策。
        """

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM memories
                WHERE user_id=?
                  AND (account_id=? OR account_id IS NULL)
                  AND memory_type IN ('semantic', 'episodic', 'procedural')
                  AND status='active'
                  AND (valid_to IS NULL OR valid_to > ?)
                """,
                (user_id, account_id, _now()),
            ).fetchall()

        normalized_contact = (contact or "").strip().lower()
        query_terms = _topic_terms(query_text)
        relevant: list[dict[str, Any]] = []
        general_preferences: list[dict[str, Any]] = []
        background_rules: list[dict[str, Any]] = []
        now = datetime.now(UTC)
        for row in rows:
            item = self._memory_row(row)
            structured = item["structured_value"]
            item_contact = str(structured.get("contact") or "").strip().lower()
            contact_match = bool(
                normalized_contact
                and item_contact
                and item_contact == normalized_contact
            )
            memory_text = (
                f"{item['content']} {structured.get('subject', '')} "
                f"{structured.get('contact_name', '')}"
            )
            shared_terms = query_terms & _topic_terms(memory_text)
            topic_match = len(shared_terms) >= 2 or any(
                len(term) >= 4 for term in shared_terms
            )

            score = float(item["confidence"]) * 0.4 + float(item["importance"]) * 0.25
            score += {"procedural": 0.18, "semantic": 0.15, "episodic": 0.08}.get(
                item["memory_type"], 0
            )
            score += 0.1 if item["account_id"] == account_id else 0.04
            if contact_match:
                score += 0.45
            if topic_match:
                score += 0.35
            updated_at = datetime.fromisoformat(item["updated_at"])
            age_days = max(0.0, (now - updated_at).total_seconds() / 86400)
            score += max(0.02, 0.12 * (1 - min(age_days, 180) / 180))
            item["score"] = round(score, 4)
            item["contact_match"] = contact_match
            item["topic_match"] = topic_match

            if item["memory_type"] == "procedural":
                item["evidence_group"] = "background_rule"
                item["match_reason"] = "background_rule"
                background_rules.append(item)
                continue

            if item_contact and not contact_match and item["memory_type"] == "semantic":
                continue

            if (contact_match or topic_match) and score >= self.memory_min_score:
                item["match_reason"] = (
                    "same_contact" if contact_match else "related_topic"
                )
                item["evidence_group"] = "relevant"
                relevant.append(item)
            elif (
                not item_contact
                and item["memory_type"] == "semantic"
                and item["source_type"] == "user_explicit"
                and structured.get("scope") in {"global", "account"}
            ):
                item["match_reason"] = "general_preference"
                item["evidence_group"] = "general_preference"
                general_preferences.append(item)
            else:
                continue

        relevant.sort(
            key=lambda item: (item["score"], item["updated_at"]), reverse=True
        )
        general_preferences.sort(key=lambda item: item["updated_at"], reverse=True)
        background_rules.sort(
            key=lambda item: (item["importance"], item["updated_at"]), reverse=True
        )
        return relevant[:limit] + general_preferences[:4] + background_rules[:4]

    def create_explicit_memory(
        self,
        *,
        user_id: str,
        account_id: str | None,
        memory_type: str,
        content: str,
    ) -> dict[str, Any]:
        """保存用户明确输入的偏好或规则，赋予最高初始置信度。"""

        source_id = f"user:{uuid5(NAMESPACE_URL, f'{user_id}:{account_id}:{memory_type}:{content}:{_now()}').hex}"
        normalized_content = content.strip()
        rule_code = _infer_rule_code(memory_type, normalized_content)
        structured_value = {"scope": "global" if account_id is None else "account"}
        if rule_code:
            structured_value["rule_code"] = rule_code
        return self.upsert_memory(
            memory_id=f"mem-{uuid5(NAMESPACE_URL, source_id).hex[:12]}",
            user_id=user_id,
            account_id=account_id,
            memory_type=memory_type,
            content=normalized_content,
            structured_value=structured_value,
            source_type="user_explicit",
            source_id=source_id,
            confidence=1.0,
            importance=1.0,
            status="active",
        )

    def update_memory(
        self,
        memory_id: str,
        *,
        content: str | None = None,
        status: str | None = None,
        importance: float | None = None,
    ) -> dict[str, Any]:
        """编辑、启用或停用记忆，并保留版本递增。"""

        current = self.get_memory(memory_id)
        next_content = content.strip() if content is not None else current["content"]
        next_status = status or current["status"]
        next_confidence = float(current["confidence"])
        if current["status"] == "candidate" and next_status == "active":
            next_confidence = max(0.8, next_confidence)
        if not next_content:
            raise ValueError("记忆内容不能为空")
        if next_status not in {"active", "candidate", "inactive", "archived"}:
            raise ValueError("无效的记忆状态")
        structured_value = dict(current["structured_value"])
        if current["memory_type"] == "procedural":
            structured_value.pop("rule_code", None)
            rule_code = _infer_rule_code(current["memory_type"], next_content)
            if rule_code:
                structured_value["rule_code"] = rule_code
        return self.upsert_memory(
            memory_id=current["memory_id"],
            user_id=current["user_id"],
            account_id=current["account_id"],
            memory_type=current["memory_type"],
            content=next_content,
            structured_value=structured_value,
            fingerprint=current["fingerprint"],
            source_type=current["source_type"],
            source_id=current["source_id"],
            confidence=next_confidence,
            importance=importance if importance is not None else current["importance"],
            status=next_status,
            valid_from=current["valid_from"],
            valid_to=current["valid_to"],
            version=int(current["version"]) + 1,
            evidence_count=current["evidence_count"],
        )

    def delete_memory(self, memory_id: str) -> None:
        """软删除记忆，保留审计记录但不再参与检索。"""

        # 先确认记忆存在：不存在时这里会抛 KeyError，符合调用方预期。
        self.get_memory(memory_id)
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE memories
                SET status='deleted', version=version+1, updated_at=?
                WHERE memory_id=?
                """,
                (_now(), memory_id),
            )
