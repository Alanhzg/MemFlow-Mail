"""测试阶段2 QQ 邮箱接入。Tests for the stage 2 QQ mail integration."""

from __future__ import annotations

import imaplib
from email.message import EmailMessage
from typing import Any

import pytest

from app.persistence import SQLiteRepository
from app.providers import MailProviderError, QQMailProvider, parse_message
from app.security_credentials import CredentialCipher
from app.service import MailWorkflowService


def _raw_chinese_message() -> bytes:
    message = EmailMessage()
    message["Message-ID"] = "<original@example.com>"
    message["In-Reply-To"] = "<parent@example.com>"
    message["References"] = "<root@example.com> <parent@example.com>"
    message["From"] = "王老师 <teacher@example.com>"
    message["To"] = "学生 <student@qq.com>"
    message["Subject"] = "项目进度确认"
    message["Auto-Submitted"] = "auto-generated"
    message["Precedence"] = "bulk"
    message["List-ID"] = "project-updates.example.com"
    message["List-Unsubscribe"] = "<mailto:unsubscribe@example.com>"
    message.set_content("请回复本周项目进度。")
    message.add_alternative(
        "<p>请回复<strong>本周项目进度</strong>。</p><script>bad()</script>",
        subtype="html",
    )
    message.add_attachment(
        b"demo",
        maintype="application",
        subtype="octet-stream",
        filename="说明.txt",
    )
    return message.as_bytes()


def test_parse_chinese_message_thread_and_attachment_metadata():
    parsed = parse_message(
        _raw_chinese_message(),
        account_id="qq-test",
        external_id="qq:9:12",
        uid=12,
    )

    assert parsed["subject"] == "项目进度确认"
    assert parsed["body"] == "请回复本周项目进度。"
    assert parsed["from_name"] == "王老师"
    assert parsed["internet_message_id"] == "<original@example.com>"
    assert parsed["references"] == ["<root@example.com>", "<parent@example.com>"]
    assert parsed["auto_submitted"] == "auto-generated"
    assert parsed["precedence"] == "bulk"
    assert parsed["list_id"] == "project-updates.example.com"
    assert parsed["list_unsubscribe"] == "<mailto:unsubscribe@example.com>"
    assert parsed["attachments"] == [
        {
            "filename": "说明.txt",
            "content_type": "application/octet-stream",
            "size": 4,
        }
    ]


def test_credential_cipher_never_stores_plaintext(tmp_path):
    cipher = CredentialCipher(tmp_path / "credential.key")
    encrypted = cipher.encrypt("qq-client-authorization-code")

    assert encrypted != "qq-client-authorization-code"
    assert cipher.decrypt(encrypted) == "qq-client-authorization-code"
    assert b"qq-client-authorization-code" not in (tmp_path / "credential.key").read_bytes()


def test_repository_deduplicates_same_external_message(tmp_path):
    repository = SQLiteRepository(tmp_path / "mail.sqlite3")
    message = {
        "message_id": "qq:1:8",
        "external_id": "qq:1:8",
        "internet_message_id": "<same@example.com>",
        "account_id": "qq-test",
        "from": "teacher@example.com",
        "subject": "中文主题",
        "body": "中文正文",
    }

    assert repository.upsert_mail_messages([message]) == 1
    assert repository.upsert_mail_messages([message]) == 0
    assert len(repository.list_mail_messages("qq-test")["items"]) == 1


class FakeQQProvider:
    """不访问网络的 QQ Provider，用于验证完整服务流程。"""

    provider_name = "qq"
    account_id = "qq-test-account"
    last_instance: FakeQQProvider | None = None

    def __init__(
        self,
        *,
        email_address: str,
        authorization_code: str,
        receipts: object | None = None,
    ) -> None:
        self.email_address = email_address
        self.authorization_code = authorization_code
        self.receipts = receipts
        self.sent: list[dict[str, Any]] = []
        FakeQQProvider.last_instance = self

    def test_connection(self) -> dict[str, Any]:
        if self.authorization_code == "invalid":
            raise MailProviderError("QQ邮箱连接认证失败。", code="authentication_failed")
        return {"ok": True, "provider": "qq"}

    def fetch_messages(self, cursor: str | None = None) -> dict[str, Any]:
        assert cursor in (None, "99:17")
        return {
            "cursor": "17",
            "uid_validity": "99",
            "messages": [
                {
                    "message_id": "qq:99:17",
                    "external_id": "qq:99:17",
                    "internet_message_id": "<qq-original@example.com>",
                    "in_reply_to": None,
                    "references": ["<qq-root@example.com>"],
                    "account_id": self.account_id,
                    "uid": 17,
                    "from": "teacher@example.com",
                    "from_name": "王老师",
                    "to": [self.email_address],
                    "cc": [],
                    "subject": "项目进度确认",
                    "body": "请回复本周项目进度，并确认周五前提交。",
                    "attachments": [],
                    "is_read": False,
                }
            ],
        }

    def get_message(self, external_id: str) -> dict[str, Any]:
        raise AssertionError(f"真实邮件应从本地仓库读取：{external_id}")

    def mark_as_read(self, external_id: str) -> None:
        del external_id

    def create_draft(self, reply: dict[str, Any]) -> str:
        del reply
        return "draft-id"

    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]:
        self.sent.append({**reply, "idempotency_key": idempotency_key})
        return {
            "provider": "qq",
            "executed": True,
            "status": "sent",
            "message_id": "<sent@qq.com>",
            "idempotency_key": idempotency_key,
        }


def test_single_qq_account_sync_hitl_and_threaded_send(tmp_path):
    db_path = tmp_path / "stage2.sqlite3"
    with MailWorkflowService(
        db_path,
        credential_key_path=tmp_path / "credential.key",
        qq_provider_factory=FakeQQProvider,
    ) as service:
        account = service.bind_qq_account("student@qq.com", "client-code-123")
        first_sync = service.sync_messages()
        second_sync = service.sync_messages()
        paused = service.start("qq:99:17", thread_id="qq-thread")

        assert account["email_address"] == "st***@qq.com"
        assert first_sync["inserted"] == 1
        assert second_sync["inserted"] == 0
        assert paused.get("__interrupt__")
        assert FakeQQProvider.last_instance is not None
        assert FakeQQProvider.last_instance.sent == []

        final = service.resume("qq-thread", {"decision": "approve"})

        assert final["execution_result"]["status"] == "sent"
        sent = FakeQQProvider.last_instance.sent[0]
        assert sent["in_reply_to"] == "<qq-original@example.com>"
        assert sent["references"] == ["<qq-root@example.com>"]

    stored = SQLiteRepository(db_path).get_mail_account()
    assert stored is not None
    assert stored["encrypted_authorization_code"] != "client-code-123"


def test_connection_check_does_not_change_last_sync_time(tmp_path):
    with MailWorkflowService(
        tmp_path / "connection-test.sqlite3",
        credential_key_path=tmp_path / "credential.key",
        qq_provider_factory=FakeQQProvider,
    ) as service:
        service.bind_qq_account("student@qq.com", "client-code-123")
        account = service.repository.get_mail_account()

        result = service.test_mail_connection()

        assert result["ok"] is True
        assert account is not None
        state = service.repository.get_sync_state(account["account_id"])
        assert state is not None
        assert state["status"] == "idle"
        assert state["last_synced_at"] is None

def test_failed_connection_does_not_save_credentials(tmp_path):
    with MailWorkflowService(
        tmp_path / "failed.sqlite3",
        credential_key_path=tmp_path / "credential.key",
        qq_provider_factory=FakeQQProvider,
    ) as service:
        with pytest.raises(MailProviderError):
            service.bind_qq_account("student@qq.com", "invalid")
        assert service.repository.get_mail_account() is None


def test_binding_qq_hides_pending_mock_approval(tmp_path):
    with MailWorkflowService(
        tmp_path / "isolated.sqlite3",
        credential_key_path=tmp_path / "credential.key",
        qq_provider_factory=FakeQQProvider,
    ) as service:
        service.start("mock-004", thread_id="old-mock-risk")
        assert len(service.list_pending_approvals()) == 1

        service.bind_qq_account("student@qq.com", "client-code-123")

        assert service.list_pending_approvals() == []
        assert service.repository.get_approval("old-mock-risk")["status"] == "pending"


class FakeSMTP:
    """记录 SMTP 调用，验证连接测试不会误发邮件。"""

    instances: list[FakeSMTP] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs
        self.sent_messages: list[EmailMessage] = []
        FakeSMTP.instances.append(self)

    def login(self, email_address: str, authorization_code: str) -> None:
        assert email_address == "student@qq.com"
        assert authorization_code == "client-code"

    def noop(self) -> tuple[int, bytes]:
        return 250, b"OK"

    def send_message(self, message: EmailMessage) -> dict[str, Any]:
        self.sent_messages.append(message)
        return {}

    def quit(self) -> None:
        return None


class FakeIMAP:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs

    def login(self, email_address: str, authorization_code: str) -> None:
        assert email_address == "student@qq.com"
        assert authorization_code == "client-code"

    def noop(self) -> tuple[str, list[bytes]]:
        return "OK", [b""]

    def logout(self) -> None:
        return None


def test_qq_connection_test_does_not_send_and_reply_keeps_thread_headers():
    FakeSMTP.instances.clear()
    provider = QQMailProvider(
        email_address="student@qq.com",
        authorization_code="client-code",
        imap_factory=FakeIMAP,
        smtp_factory=FakeSMTP,
    )

    assert provider.test_connection()["ok"] is True
    assert FakeSMTP.instances[0].sent_messages == []

    result = provider.send_reply(
        {
            "account_id": provider.account_id,
            "to": "teacher@example.com",
            "subject": "Re: 项目进度",
            "body": "王老师您好，已收到。",
            "in_reply_to": "<original@example.com>",
            "references": ["<root@example.com>"],
        },
        idempotency_key="qq-thread:send_email",
    )

    sent = FakeSMTP.instances[1].sent_messages[0]
    assert result["status"] == "sent"
    assert sent["In-Reply-To"] == "<original@example.com>"
    assert sent["References"] == "<root@example.com> <original@example.com>"
    assert sent["Message-ID"]


def test_qq_connection_reports_imap_authentication_failure():
    class RejectingIMAP(FakeIMAP):
        def login(self, email_address: str, authorization_code: str) -> None:
            del email_address, authorization_code
            raise imaplib.IMAP4.error("server detail must not be exposed")

    provider = QQMailProvider(
        email_address="student@qq.com",
        authorization_code="client-code",
        imap_factory=RejectingIMAP,
        smtp_factory=FakeSMTP,
    )

    with pytest.raises(MailProviderError) as raised:
        provider.test_connection()

    assert raised.value.code == "authentication_failed"
    assert str(raised.value) == (
        "QQ邮箱 IMAP 认证失败，请重新生成授权码，并确认 IMAP/SMTP 服务已开启。"
    )
    assert "server detail" not in str(raised.value)


def test_qq_connection_reports_smtp_timeout_after_imap_succeeds():
    class TimeoutSMTP(FakeSMTP):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            del args, kwargs
            raise TimeoutError("secret server detail")

    provider = QQMailProvider(
        email_address="student@qq.com",
        authorization_code="client-code",
        imap_factory=FakeIMAP,
        smtp_factory=TimeoutSMTP,
    )

    with pytest.raises(MailProviderError) as raised:
        provider.test_connection()

    assert raised.value.code == "connection_timeout"
    assert str(raised.value) == (
        "QQ邮箱 SMTP 连接超时，请检查网络或代理设置后重试。"
    )
    assert "secret server detail" not in str(raised.value)
