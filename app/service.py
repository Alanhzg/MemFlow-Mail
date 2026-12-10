"""阶段4应用服务。Stage 4 application service."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.graph import build_graph
from app.local_docs import build_doc_store
from app.mock_data import MOCK_MEMORIES, initial_state
from app.mock_model import MockModel
from app.persistence import SQLiteRepository
from app.providers import (
    CalendarProvider,
    MailProvider,
    MailProviderError,
    MockCalendarProvider,
    MockMailProvider,
    NetEaseMailProvider,
    QQMailProvider,
)
from app.schemas import ApprovalDecision
from app.security import redact_sensitive
from app.security_credentials import CredentialCipher
from app.settings import DEFAULT_MEMORY_MIN_SCORE, Settings
from app.telemetry import set_span_attribute, span

QQProviderFactory = Callable[..., MailProvider]


class RunConflictError(ValueError):
    """启动参数与已有运行冲突，调用方应返回 HTTP 409。"""


def _masked_email(email_address: str) -> str:
    """仅向界面展示脱敏邮箱地址。"""

    local, domain = email_address.split("@", 1)
    visible = local[:2] if len(local) > 2 else local[:1]
    return f"{visible}***@{domain}"


class MailWorkflowService:
    """协调 Provider、LangGraph、凭据加密和 SQLite 业务仓库。"""

    def __init__(
        self,
        db_path: str | Path,
        provider: MailProvider | None = None,
        *,
        credential_key_path: str | Path | None = None,
        qq_provider_factory: QQProviderFactory = QQMailProvider,
        model: MockModel | None = None,
        calendar_provider: CalendarProvider | None = None,
        memory_min_score: float = DEFAULT_MEMORY_MIN_SCORE,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.repository = SQLiteRepository(
            self.db_path, memory_min_score=memory_min_score
        )
        self.cipher = CredentialCipher(
            credential_key_path or self.db_path.with_name("credential.key")
        )
        self._qq_provider_factory = qq_provider_factory
        self.settings = Settings()
        self.model = model or MockModel()
        self._explicit_provider = provider is not None
        self.provider = (
            provider or self._provider_from_saved_account() or self._mock_provider()
        )
        self.calendar_provider = calendar_provider or MockCalendarProvider(
            self.repository.list_calendar_events()
        )
        self._start_lock = Lock()
        self._seed_demo_memory()
        # 白名单为空时 store.enabled 为 False，检索节点直接返回空结果，
        # 图结构与既有行为都不受影响。
        self.doc_store = build_doc_store(
            self.settings.doc_roots, max_results=self.settings.doc_max_results
        )

        os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
        self._checkpoint_connection = sqlite3.connect(
            self.db_path, check_same_thread=False, timeout=10
        )
        self.checkpointer = SqliteSaver(self._checkpoint_connection)
        self._rebuild_graph()

    def _mock_provider(self) -> MockMailProvider:
        """Mock Provider 也接持久化回执，行为与真实邮箱一致。"""

        return MockMailProvider(receipts=self.repository)

    def _provider_from_saved_account(self) -> MailProvider | None:
        account = self.repository.get_mail_account()
        if account is None:
            return None
        secret = self.cipher.decrypt(account["encrypted_authorization_code"])
        provider = account["provider"]
        if provider in {"163", "126", "yeah"}:
            return NetEaseMailProvider(
                provider_name=provider,
                email_address=account["email_address"],
                authorization_code=secret,
                receipts=self.repository,
            )
        if provider == "qq":
            return self._qq_provider_factory(
                email_address=account["email_address"],
                authorization_code=secret,
                receipts=self.repository,
            )
        return None

    def _rebuild_graph(self) -> None:
        self.graph = build_graph(
            model=self.model,
            checkpointer=self.checkpointer,
            provider=self.provider,
            memory_reader=self.retrieve_memories,
            memory_writer=self.repository.create_candidate_memory,
            doc_store=self.doc_store,
        )

    def _seed_demo_memory(self) -> None:
        memory = MOCK_MEMORIES[0]
        self.repository.upsert_memory(
            memory_id=memory["memory_id"],
            user_id="user-demo",
            account_id="account-mock",
            memory_type=memory["memory_type"],
            content=memory["content"],
            source_type="fixture",
            source_id=memory["source_id"],
            confidence=1.0,
            structured_value={
                "contact": "teacher@example.com",
                "contact_role": "teacher",
                "scope": "mock",
            },
            importance=0.6,
            status="active",
        )
        self.repository.upsert_memory(
            memory_id="mem-policy-sensitive-action",
            user_id="user-demo",
            account_id=None,
            memory_type="procedural",
            content="涉及付款、账号、合同或转账的邮件必须人工处理，禁止自动发送。",
            structured_value={
                "rule_code": "SENSITIVE_ACTION_REQUIRES_REVIEW",
                "action": "manual_review",
            },
            source_type="system_policy",
            source_id="stage-3-policy-sensitive-action",
            confidence=1.0,
            importance=1.0,
            status="active",
        )

    def _saved_account_statuses(self) -> list[dict[str, Any]]:
        return [
            {**account, "email_address": _masked_email(account["email_address"])}
            for account in self.repository.list_mail_accounts()
        ]

    def activate_saved_mail_account(self, account_id: str) -> dict[str, Any]:
        account = self.repository.get_mail_account_by_id(account_id)
        if account is None:
            raise KeyError("找不到已保存的邮箱凭据")
        if not self.repository.activate_mail_account(account_id):
            raise KeyError("找不到已保存的邮箱凭据")
        candidate = self._provider_from_saved_account()
        if candidate is None:
            raise KeyError("找不到已保存的邮箱凭据")
        self.provider = candidate
        self._explicit_provider = False
        self._rebuild_graph()
        return self.account_status()

    def account_status(self) -> dict[str, Any]:
        model_name = getattr(self.model, "provider_name", "mock")
        account = self.repository.get_mail_account()
        saved_accounts = self._saved_account_statuses()
        if account is None or self._explicit_provider:
            return {"connected": False, "provider": self.provider.provider_name, "model": model_name, "saved_accounts": saved_accounts}
        sync_state = self.repository.get_sync_state(account["account_id"])
        return {"connected": True, "provider": account["provider"], "account_id": account["account_id"], "email_address": _masked_email(account["email_address"]), "status": account["status"], "last_error": account["last_error"], "sync": sync_state, "model": model_name, "saved_accounts": saved_accounts}

    def bind_email_account(self, provider: str, email_address: str, authorization_code: str) -> dict[str, Any]:
        if provider == "qq":
            if email_address.rsplit("@", 1)[-1].lower() not in {"qq.com", "foxmail.com"}:
                raise ValueError("QQ 邮箱类型需要使用 @qq.com 或 @foxmail.com 地址")
            candidate = self._qq_provider_factory(
                email_address=email_address,
                authorization_code=authorization_code,
                receipts=self.repository,
            )
        elif provider in {"163", "126", "yeah"}:
            candidate = NetEaseMailProvider(
                provider_name=provider,
                email_address=email_address,
                authorization_code=authorization_code,
                receipts=self.repository,
            )
        else:
            raise ValueError("不支持的邮箱类型")
        candidate.test_connection()
        self.repository.save_mail_account(account_id=candidate.account_id, provider=provider, email_address=email_address, encrypted_authorization_code=self.cipher.encrypt(authorization_code))
        self.provider = candidate
        self._explicit_provider = False
        self._rebuild_graph()
        return self.account_status()

    def bind_qq_account(self, email_address: str, authorization_code: str) -> dict[str, Any]:
        return self.bind_email_account("qq", email_address, authorization_code)

    def unbind_mail_account(self) -> None:
        account = self.repository.get_mail_account()
        if account is not None:
            self.repository.delete_mail_account(account["account_id"])
        self.provider = self._provider_from_saved_account() or self._mock_provider()
        self._explicit_provider = False
        self._rebuild_graph()

    def unbind_qq_account(self) -> None:
        self.unbind_mail_account()

    def test_mail_connection(self) -> dict[str, Any]:
        """验证当前 Provider，但不把测试时间误记为邮件同步时间。"""

        if self.repository.get_mail_account() is None:
            raise ValueError("尚未绑定邮箱")
        return self.provider.test_connection()

    def sync_messages(self) -> dict[str, Any]:
        account = self.repository.get_mail_account()
        if account is None:
            raise ValueError("尚未绑定邮箱")
        sync_state = self.repository.get_sync_state(account["account_id"]) or {}
        try:
            cursor = sync_state.get("cursor")
            uid_validity = sync_state.get("uid_validity")
            cursor_token = (
                f"{uid_validity}:{cursor}" if uid_validity and cursor else None
            )
            result = self.provider.fetch_messages(cursor_token)
            inserted = self.repository.upsert_mail_messages(result["messages"])
            self.repository.save_sync_result(
                account["account_id"],
                status="success",
                cursor=result.get("cursor"),
                uid_validity=result.get("uid_validity"),
            )
            return {
                "ok": True,
                "fetched": len(result["messages"]),
                "inserted": inserted,
                "cursor": result.get("cursor"),
            }
        except MailProviderError as exc:
            self.repository.save_sync_result(
                account["account_id"], status="error", error=redact_sensitive(str(exc))
            )
            raise

    def list_messages(
        self, *, query: str = "", offset: int = 0, limit: int = 20
    ) -> dict[str, Any]:
        account = self.repository.get_mail_account()
        if account is not None and not self._explicit_provider:
            return self.repository.list_mail_messages(
                account["account_id"], query=query, offset=offset, limit=limit
            )

        messages = self.provider.fetch_messages()["messages"]
        normalized_query = query.strip().lower()
        if normalized_query:
            messages = [
                message
                for message in messages
                if normalized_query
                in " ".join(
                    str(message.get(field, "")).lower()
                    for field in ("subject", "from", "from_name")
                )
            ]
        total = len(messages)
        items = messages[offset : offset + limit]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(items) < total,
        }

    def list_memories(self, *, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        """分页读取当前邮箱可见的账户级和全局记忆。"""

        account = self.repository.get_mail_account()
        account_id = account["account_id"] if account else "account-mock"
        return self.repository.list_memories_page(
            account_id=account_id, offset=offset, limit=limit
        )

    def list_runs(self, *, offset: int = 0, limit: int = 20) -> dict[str, Any]:
        """分页读取运行记录，避免每次请求返回全部状态快照。"""

        return self.repository.list_runs_page(offset=offset, limit=limit)

    def summary(self) -> dict[str, int]:
        """返回侧边栏需要的待办计数。

        徽标只显示数字，不必为了一个数字拉取完整审批列表；统计口径与
        :meth:`list_pending_approvals` 一致，都只算当前邮箱账户。
        """

        account = self.repository.get_mail_account()
        account_id = account["account_id"] if account else self.provider.account_id
        return {
            "pending_approvals": self.repository.count_pending_approvals(account_id),
            "pending_calendar": self.repository.count_pending_calendar_approvals(),
        }

    def retrieve_memories(
        self,
        user_id: str,
        account_id: str | None,
        email: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """为当前邮件检索有证据来源的相关记忆。"""

        return self.repository.search_memories(
            user_id=user_id,
            account_id=account_id,
            contact=email.get("from"),
            query_text=f"{email.get('subject', '')} {email.get('body', '')}",
        )

    def create_memory(
        self,
        *,
        memory_type: str,
        content: str,
        scope: str,
    ) -> dict[str, Any]:
        account = self.repository.get_mail_account()
        current_account_id = (
            account["account_id"] if account else self.provider.account_id
        )
        return self.repository.create_explicit_memory(
            user_id="user-demo",
            account_id=None if scope == "global" else current_account_id,
            memory_type=memory_type,
            content=content,
        )

    def update_memory(
        self,
        memory_id: str,
        *,
        content: str | None,
        status: str | None,
        importance: float | None,
    ) -> dict[str, Any]:
        self._ensure_memory_visible(memory_id)
        return self.repository.update_memory(
            memory_id,
            content=content,
            status=status,
            importance=importance,
        )

    def delete_memory(self, memory_id: str) -> None:
        self._ensure_memory_visible(memory_id)
        self.repository.delete_memory(memory_id)

    def _ensure_memory_visible(self, memory_id: str) -> None:
        item = self.repository.get_memory(memory_id)
        account = self.repository.get_mail_account()
        account_id = account["account_id"] if account else self.provider.account_id
        if item["user_id"] != "user-demo" or item["account_id"] not in {
            None,
            account_id,
        }:
            raise KeyError(f"未找到记忆：{memory_id}")

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        """只展示当前邮箱账户的待审批任务，隔离历史 Mock 或其他账户。"""

        account = self.repository.get_mail_account()
        account_id = account["account_id"] if account else self.provider.account_id
        visible: list[dict[str, Any]] = []
        for task in self.repository.list_pending_approvals():
            try:
                run = self.repository.get_run(task["thread_id"])
            except KeyError:
                continue
            if run["state"].get("account_id") == account_id:
                if "original_email" not in task["request"]:
                    email = run["state"].get("email", {})
                    task = {
                        **task,
                        "request": {
                            **task["request"],
                            "original_email": {
                                "from": email.get("from", ""),
                                "from_name": email.get("from_name"),
                                "subject": email.get("subject", ""),
                                "body": email.get("body", ""),
                            },
                        },
                    }
                visible.append(task)
        return visible

    def start(
        self,
        email_id: str,
        *,
        thread_id: str | None = None,
        reprocess: bool = False,
    ) -> dict[str, Any]:
        result, _ = self.start_with_result(
            email_id, thread_id=thread_id, reprocess=reprocess
        )
        return result

    def start_with_result(
        self,
        email_id: str,
        *,
        thread_id: str | None = None,
        reprocess: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        """Return the workflow state and whether an existing run was reused."""

        active_account = self.repository.get_mail_account()
        if active_account is not None and email_id.startswith(f"{active_account['provider']}:"):
            email = self.repository.get_mail_message(email_id)
        else:
            email = self.provider.get_message(email_id)
        account_id = email.get("account_id", self.provider.account_id)

        with self._start_lock:
            if thread_id is not None:
                try:
                    existing = self.repository.get_run(thread_id)
                except KeyError:
                    existing = None
                if existing is not None:
                    existing_account = existing["state"].get("account_id")
                    if existing["email_id"] != email_id or existing_account != account_id:
                        raise RunConflictError(
                            f"运行标识 {thread_id} 已用于另一封邮件"
                        )
                    if reprocess:
                        raise RunConflictError("重新处理必须使用新的运行标识")
                    return existing["state"], True

            pending = self.repository.find_latest_run(
                account_id=account_id,
                email_id=email_id,
                statuses={"pending_approval"},
            )
            if pending is not None:
                if reprocess:
                    raise RunConflictError("这封邮件已有待审批任务，请先处理该任务后再重新处理")
                return pending["state"], True

            if not reprocess:
                previous = self.repository.find_latest_run(
                    account_id=account_id,
                    email_id=email_id,
                )
                if previous is not None:
                    return previous["state"], True

            resolved_thread_id = thread_id or f"thread-{uuid4().hex}"
            config = {"configurable": {"thread_id": resolved_thread_id}}
            # 机器处理段：span 在首次 interrupt 处结束，不含人工等待
            with span("mail.run", **{
                "mail.thread_id": resolved_thread_id,
                "mail.account_id": account_id,
                "mail.phase": "triage",
            }):
                result = self.graph.invoke(
                    initial_state(email, thread_id=resolved_thread_id), config
                )
                set_span_attribute(
                    "mail.classification", result.get("classification")
                )
                set_span_attribute("mail.risk_level", result.get("risk_level"))
            interrupts = result.get("__interrupt__", ())
            status = "pending_approval" if interrupts else "completed"
            self.repository.save_run(result, status)
            if interrupts:
                self.repository.save_pending_approval(
                    resolved_thread_id, interrupts[0].value
                )
            suggestion = result.get("calendar_suggestion") or {}
            if suggestion.get("event"):
                self.repository.save_calendar_approval(
                    action=suggestion["action"],
                    event=suggestion["event"],
                    source_thread_id=resolved_thread_id,
                )
            return result, False

    def start_stream(
        self,
        email_id: str,
        *,
        thread_id: str | None = None,
        reprocess: bool = False,
    ) -> Iterator[dict[str, Any]]:
        """流式启动一次运行，逐条产出 SSE 事件。

        事件类型：
        - `node`      某个节点执行完成
        - `draft_delta` 草稿文本增量（前端增量渲染）
        - `draft_done`  草稿生成完毕
        - `draft_reset` 流式中途失败，已推送内容作废
        - `interrupt` 流程停在审批点
        - `done`      运行已持久化
        - `error`     失败（附可展示信息）

        与 :meth:`start_with_result` 的复用/冲突规则完全一致，避免两条
        路径行为分叉。
        """

        active_account = self.repository.get_mail_account()
        if active_account is not None and email_id.startswith(
            f"{active_account['provider']}:"
        ):
            email = self.repository.get_mail_message(email_id)
        else:
            email = self.provider.get_message(email_id)
        account_id = email.get("account_id", self.provider.account_id)

        with self._start_lock:
            if thread_id is not None:
                try:
                    existing = self.repository.get_run(thread_id)
                except KeyError:
                    existing = None
                if existing is not None:
                    existing_account = existing["state"].get("account_id")
                    if existing["email_id"] != email_id or existing_account != account_id:
                        raise RunConflictError(f"运行标识 {thread_id} 已用于另一封邮件")
                    if reprocess:
                        raise RunConflictError("重新处理必须使用新的运行标识")
                    yield {"type": "done", "reused": True, "thread_id": thread_id}
                    return

            pending = self.repository.find_latest_run(
                account_id=account_id, email_id=email_id, statuses={"pending_approval"}
            )
            if pending is not None:
                if reprocess:
                    raise RunConflictError("这封邮件已有待审批任务，请先处理该任务后再重新处理")
                yield {"type": "done", "reused": True, "thread_id": pending["thread_id"]}
                return

            if not reprocess:
                previous = self.repository.find_latest_run(
                    account_id=account_id, email_id=email_id
                )
                if previous is not None:
                    yield {"type": "done", "reused": True, "thread_id": previous["thread_id"]}
                    return

            resolved_thread_id = thread_id or f"thread-{uuid4().hex}"
            config = {"configurable": {"thread_id": resolved_thread_id}}
            yield {"type": "started", "thread_id": resolved_thread_id}

            final_state: dict[str, Any] = {}
            for mode, chunk in self.graph.stream(
                initial_state(email, thread_id=resolved_thread_id),
                config,
                stream_mode=["custom", "updates"],
            ):
                if mode == "custom" and isinstance(chunk, dict):
                    yield {"type": chunk.get("kind", "event"), **chunk}
                elif mode == "updates" and isinstance(chunk, dict):
                    for node_name, node_update in chunk.items():
                        if node_name == "__interrupt__":
                            continue
                        yield {"type": "node", "node": node_name}
                        if isinstance(node_update, dict):
                            for key, value in node_update.items():
                                if key != "trace_events":
                                    final_state[key] = value

            # 从检查点取权威状态（含 interrupt 信息），保证与同步路径一致
            snapshot = self.graph.get_state(config)
            state = dict(snapshot.values)
            interrupts = snapshot.tasks[0].interrupts if snapshot.tasks else []
            status = "pending_approval" if interrupts else "completed"
            final_state.update(state)

            self.repository.save_run(final_state, status)
            if interrupts:
                self.repository.save_pending_approval(
                    resolved_thread_id, interrupts[0].value
                )
                yield {"type": "interrupt", "thread_id": resolved_thread_id}
            suggestion = state.get("calendar_suggestion") or {}
            if suggestion.get("event"):
                self.repository.save_calendar_approval(
                    action=suggestion["action"],
                    event=suggestion["event"],
                    source_thread_id=resolved_thread_id,
                )
            yield {
                "type": "done",
                "reused": False,
                "thread_id": resolved_thread_id,
                "status": status,
                "classification": state.get("classification"),
            }



    def resume(
        self,
        thread_id: str,
        decision: dict[str, Any],
    ) -> dict[str, Any]:
        """校验审批结果，并从 SQLite 检查点恢复相同线程。

        先做原子占用再执行图：并发提交同一审批时只有第一个请求能拿到
        pending -> processing 的状态迁移，其余直接 409，从而保证外部
        发信动作不会被重复执行。执行失败则退回 pending 供用户重试。
        """

        self.repository.get_approval(thread_id)
        validated = ApprovalDecision.model_validate(decision).model_dump()
        if not self.repository.claim_approval(thread_id):
            raise ValueError("审批任务已经处理，不能重复恢复")
        config = {"configurable": {"thread_id": thread_id}}
        try:
            # 执行段：与 triage 段共用 trace_id，但不含人工等待时间
            with span("mail.run", **{
                "mail.thread_id": thread_id,
                "mail.phase": "execute",
            }):
                result = self.graph.invoke(Command(resume=validated), config)
        except MailProviderError as exc:
            self.repository.release_approval(thread_id)
            account = self.repository.get_mail_account()
            if account is not None:
                self.repository.save_sync_result(
                    account["account_id"], status="error", error=redact_sensitive(str(exc))
                )
            raise
        except BaseException:
            self.repository.release_approval(thread_id)
            raise
        self.repository.complete_approval(thread_id, validated)
        self.repository.save_run(result, "completed")
        return result

    def list_calendar_events(self) -> list[dict[str, Any]]:
        """只读日历查询可直接执行，不需要 HITL。"""

        return self.calendar_provider.list_events(None, None)

    def find_calendar_free_slots(
        self, start: str, end: str, duration_minutes: int
    ) -> list[dict[str, str]]:
        """查询指定区间的空闲时段；只读操作不需要人工审批。"""

        start_at = datetime.fromisoformat(start)
        end_at = datetime.fromisoformat(end)
        if end_at <= start_at:
            raise ValueError("结束时间必须晚于开始时间")
        if not 15 <= duration_minutes <= 480:
            raise ValueError("时长必须在 15 到 480 分钟之间")
        return self.calendar_provider.find_free_slots(start, end, duration_minutes)

    def list_calendar_approvals(self) -> list[dict[str, Any]]:
        return self.repository.list_calendar_approvals()

    def find_calendar_conflicts(
        self,
        event: dict[str, Any],
        *,
        exclude_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """返回与候选时间严格重叠的日程；首尾相接不算冲突。"""

        start_at = datetime.fromisoformat(event["start_at"])
        end_at = datetime.fromisoformat(event["end_at"])
        candidates = self.calendar_provider.list_events(
            event["start_at"], event["end_at"]
        )
        return [
            item
            for item in candidates
            if item.get("event_id") != exclude_event_id
            and start_at < datetime.fromisoformat(item["end_at"])
            and end_at > datetime.fromisoformat(item["start_at"])
        ]

    def propose_calendar_action(
        self,
        *,
        action: str,
        event_id: str | None,
        event: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """所有日历写操作只创建待审批任务，不在这里直接执行。"""

        if action in {"update", "delete"}:
            current = self.repository.get_calendar_event(event_id or "")
            if action == "delete":
                event = current
        return self.repository.save_calendar_approval(
            action=action,
            event=event or {},
            event_id=event_id,
        )

    def decide_calendar_action(
        self,
        task_id: str,
        *,
        decision: str,
        event: dict[str, Any] | None,
        feedback: str | None,
    ) -> dict[str, Any]:
        task = self.repository.get_calendar_approval(task_id)
        if not self.repository.claim_calendar_approval(task_id):
            raise ValueError("日程审批已经处理")
        final_event = event or task["event"]
        result: dict[str, Any] = {
            "executed": False,
            "status": "rejected",
            "action": task["action"],
        }
        try:
            if decision == "approve":
                if task["action"] in {"create", "update"}:
                    conflicts = self.find_calendar_conflicts(
                        final_event,
                        exclude_event_id=task["event_id"],
                    )
                    if conflicts:
                        titles = "、".join(item["title"] for item in conflicts)
                        raise ValueError(f"日程时间冲突，请先调整时间：{titles}")
                if task["action"] == "create":
                    saved = self.calendar_provider.create_event(final_event)
                    self.repository.save_calendar_event(saved)
                    result = {"executed": True, "status": "created", "event": saved}
                elif task["action"] == "update":
                    saved = self.calendar_provider.update_event(task["event_id"], final_event)
                    self.repository.save_calendar_event(saved)
                    result = {"executed": True, "status": "updated", "event": saved}
                elif task["action"] == "delete":
                    deleted = self.calendar_provider.delete_event(task["event_id"])
                    self.repository.delete_calendar_event(task["event_id"])
                    result = {"executed": True, "status": "deleted", **deleted}
        except BaseException:
            self.repository.release_calendar_approval(task_id)
            raise
        self.repository.complete_calendar_approval(
            task_id,
            {
                "decision": decision,
                "event": final_event,
                "feedback": feedback,
                "result": result,
            },
        )
        return result

    def close(self) -> None:
        self._checkpoint_connection.close()

    def __enter__(self) -> MailWorkflowService:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
