"""IMAP/SMTP 邮箱实现和 MIME 解析。IMAP/SMTP provider and MIME parsing."""

from __future__ import annotations

import hashlib
import imaplib
import logging
import re
import socket
import smtplib
import ssl
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.utils import getaddresses, make_msgid, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Callable

from app.providers.mail import MailProviderError


logger = logging.getLogger(__name__)


class _TextExtractor(HTMLParser):
    """把 HTML 正文转换为不执行脚本的纯文本。"""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in {"script", "style"}:
            self._ignored_depth += 1
        elif tag in {"br", "p", "div", "li", "tr"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag in {"p", "div", "li", "tr"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self._parts.append(data)

    def text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._parts)).strip()


def _address_list(message: Message, header: str) -> list[dict[str, str]]:
    return [
        {"name": name, "address": address}
        for name, address in getaddresses(message.get_all(header, []))
        if address
    ]


def _body_and_attachments(message: Message) -> tuple[str, list[dict[str, Any]]]:
    attachments: list[dict[str, Any]] = []
    plain_parts: list[str] = []
    html_parts: list[str] = []
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.is_multipart():
            continue
        filename = part.get_filename()
        disposition = part.get_content_disposition()
        payload = part.get_payload(decode=True) or b""
        if filename or disposition == "attachment":
            attachments.append(
                {
                    "filename": filename or "未命名附件",
                    "content_type": part.get_content_type(),
                    "size": len(payload),
                }
            )
            continue
        try:
            content = part.get_content()
        except (LookupError, UnicodeDecodeError):
            content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if part.get_content_type() == "text/plain":
            plain_parts.append(str(content))
        elif part.get_content_type() == "text/html":
            parser = _TextExtractor()
            parser.feed(str(content))
            html_parts.append(parser.text())
    return ("\n".join(plain_parts) or "\n".join(html_parts)).strip(), attachments


def parse_message(
    raw_message: bytes,
    *,
    account_id: str,
    external_id: str,
    uid: int,
) -> dict[str, Any]:
    """解析 RFC 邮件，同时保留线程关联头和附件元数据。"""

    message = BytesParser(policy=policy.default).parsebytes(raw_message)
    senders = _address_list(message, "from")
    recipients = _address_list(message, "to")
    cc = _address_list(message, "cc")
    body, attachments = _body_and_attachments(message)
    date_value = message.get("date")
    try:
        received_at = parsedate_to_datetime(str(date_value)).isoformat() if date_value else None
    except (TypeError, ValueError, OverflowError):
        received_at = None
    sender = senders[0] if senders else {"name": "", "address": ""}
    return {
        "message_id": external_id,
        "external_id": external_id,
        "internet_message_id": str(message.get("message-id", "")).strip(),
        "in_reply_to": str(message.get("in-reply-to", "")).strip() or None,
        "references": str(message.get("references", "")).split(),
        "auto_submitted": str(message.get("auto-submitted", "")).strip(),
        "precedence": str(message.get("precedence", "")).strip(),
        "list_id": str(message.get("list-id", "")).strip(),
        "list_unsubscribe": str(message.get("list-unsubscribe", "")).strip(),
        "account_id": account_id,
        "uid": uid,
        "from": sender["address"],
        "from_name": sender["name"],
        "to": [item["address"] for item in recipients],
        "cc": [item["address"] for item in cc],
        "subject": str(message.get("subject", "(无主题)")),
        "body": body,
        "received_at": received_at,
        "attachments": attachments,
        "is_read": False,
    }


class ImapSmtpMailProvider:
    """通过 SSL IMAP 收信、SMTP 发信的单账户 Provider。"""

    provider_name = "imap_smtp"

    def __init__(
        self,
        *,
        account_id: str,
        email_address: str,
        authorization_code: str,
        imap_host: str,
        imap_port: int,
        smtp_host: str,
        smtp_port: int,
        imap_factory: Callable[..., Any] = imaplib.IMAP4_SSL,
        smtp_factory: Callable[..., Any] = smtplib.SMTP_SSL,
        connection_timeout_seconds: float = 15.0,
    ) -> None:
        self.account_id = account_id
        self.email_address = email_address
        self._authorization_code = authorization_code
        self.imap_host = imap_host
        self.imap_port = imap_port
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self._imap_factory = imap_factory
        self._smtp_factory = smtp_factory
        self._connection_timeout_seconds = connection_timeout_seconds
        self._sent: dict[str, dict[str, Any]] = {}

    def _imap(self):
        client = self._imap_factory(
            self.imap_host,
            self.imap_port,
            ssl_context=ssl.create_default_context(),
            timeout=self._connection_timeout_seconds,
        )
        client.login(self.email_address, self._authorization_code)
        return client

    def _smtp(self):
        client = self._smtp_factory(
            self.smtp_host,
            self.smtp_port,
            context=ssl.create_default_context(),
            timeout=self._connection_timeout_seconds,
        )
        client.login(self.email_address, self._authorization_code)
        return client

    @staticmethod
    def _safe_error(exc: Exception, operation: str) -> MailProviderError:
        if isinstance(exc, (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError)):
            return MailProviderError(
                f"QQ邮箱 {operation} 认证失败，请重新生成授权码，并确认 IMAP/SMTP 服务已开启。",
                code="authentication_failed",
            )
        if isinstance(exc, socket.gaierror):
            return MailProviderError(
                f"QQ邮箱 {operation} 服务器地址解析失败，请检查 DNS 或代理设置。",
                code="dns_failed",
            )
        if isinstance(exc, (TimeoutError, socket.timeout)):
            return MailProviderError(
                f"QQ邮箱 {operation} 连接超时，请检查网络或代理设置后重试。",
                code="connection_timeout",
            )
        if isinstance(exc, ssl.SSLError):
            return MailProviderError(
                f"QQ邮箱 {operation} TLS 安全连接失败，请检查系统时间、证书或代理设置。",
                code="tls_failed",
            )
        if isinstance(exc, (OSError, smtplib.SMTPException)):
            return MailProviderError(
                f"QQ邮箱 {operation} 连接失败，请检查网络或代理设置后重试。",
                code="connection_failed",
            )
        return MailProviderError(f"QQ邮箱 {operation} 失败。", code="provider_error")

    @staticmethod
    def _log_connection_failure(exc: Exception, operation: str) -> None:
        """只记录异常类型和 errno，避免服务端文本意外带出账号信息。"""

        logger.warning(
            "QQ mail %s check failed: exception=%s errno=%s",
            operation,
            type(exc).__name__,
            getattr(exc, "errno", None),
        )

    def test_connection(self) -> dict[str, Any]:
        """只登录并执行 NOOP，绝不发送测试邮件。"""

        imap_client = smtp_client = None
        try:
            imap_client = self._imap()
            status, _ = imap_client.noop()
            if status != "OK":
                raise MailProviderError(
                    "QQ邮箱 IMAP 健康检查未返回成功。", code="imap_unavailable"
                )
        except MailProviderError:
            raise
        except Exception as exc:
            self._log_connection_failure(exc, "IMAP")
            raise self._safe_error(exc, "IMAP") from exc
        try:
            smtp_client = self._smtp()
            status, _ = smtp_client.noop()
            if status != 250:
                raise MailProviderError(
                    "QQ邮箱 SMTP 健康检查未返回成功。", code="smtp_unavailable"
                )
            return {
                "ok": True,
                "provider": self.provider_name,
                "imap": True,
                "smtp": True,
            }
        except MailProviderError:
            raise
        except Exception as exc:
            self._log_connection_failure(exc, "SMTP")
            raise self._safe_error(exc, "SMTP") from exc
        finally:
            if imap_client is not None:
                try:
                    imap_client.logout()
                except Exception:
                    pass
            if smtp_client is not None:
                try:
                    smtp_client.quit()
                except Exception:
                    pass

    def fetch_messages(self, cursor: str | None = None) -> dict[str, Any]:
        """按 UID 增量获取未读邮件，BODY.PEEK 不会将其自动标为已读。"""

        client = None
        try:
            client = self._imap()
            status, _ = client.select("INBOX", readonly=True)
            if status != "OK":
                raise MailProviderError("QQ邮箱无法打开收件箱。", code="mailbox_unavailable")
            uid_validity = "1"
            response = client.response("UIDVALIDITY")
            if response and response[1] and response[1][0]:
                value = response[1][0]
                uid_validity = value.decode() if isinstance(value, bytes) else str(value)
            cursor_validity, _, cursor_uid = (cursor or "").partition(":")
            last_uid = int(cursor_uid) if cursor_uid and cursor_validity == uid_validity else 0
            start_uid = max(last_uid + 1, 1)
            status, search_data = client.uid("search", None, "UNSEEN", f"UID {start_uid}:*")
            if status != "OK":
                raise MailProviderError("QQ邮箱查询未读邮件失败。", code="fetch_failed")
            uid_values = [int(value) for value in (search_data[0] or b"").split()]
            messages: list[dict[str, Any]] = []
            for uid in uid_values:
                status, fetched = client.uid("fetch", str(uid), "(BODY.PEEK[] FLAGS)")
                if status != "OK" or not fetched:
                    continue
                raw = next(
                    (item[1] for item in fetched if isinstance(item, tuple) and len(item) > 1),
                    None,
                )
                if not raw:
                    continue
                external_id = f"qq:{uid_validity}:{uid}"
                messages.append(
                    parse_message(
                        raw,
                        account_id=self.account_id,
                        external_id=external_id,
                        uid=uid,
                    )
                )
            max_uid = max(uid_values, default=last_uid)
            return {"messages": messages, "cursor": str(max_uid), "uid_validity": uid_validity}
        except MailProviderError:
            raise
        except Exception as exc:
            raise self._safe_error(exc, "收信") from exc
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

    def get_message(self, external_id: str) -> dict[str, Any]:
        raise MailProviderError("真实邮件请先同步到本地后再处理。", code="sync_required")

    def mark_as_read(self, external_id: str) -> None:
        match = re.fullmatch(r"qq:[^:]+:(\d+)", external_id)
        if not match:
            raise MailProviderError("邮件标识无效。", code="invalid_message_id")
        client = None
        try:
            client = self._imap()
            client.select("INBOX")
            status, _ = client.uid("store", match.group(1), "+FLAGS", "(\\Seen)")
            if status != "OK":
                raise MailProviderError("QQ邮箱标记已读失败。", code="mark_read_failed")
        except MailProviderError:
            raise
        except Exception as exc:
            raise self._safe_error(exc, "标记已读") from exc
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

    def create_draft(self, reply: dict[str, Any]) -> str:
        del reply
        raise MailProviderError("阶段2暂不写入 QQ 草稿箱。", code="not_supported")

    def send_reply(
        self, reply: dict[str, Any], *, idempotency_key: str
    ) -> dict[str, Any]:
        """发送带原邮件线程头的回复；调用方必须先完成人工审批。"""

        if idempotency_key in self._sent:
            return dict(self._sent[idempotency_key])
        if reply.get("account_id") != self.account_id:
            raise MailProviderError("审批任务与当前 QQ 邮箱不匹配。", code="account_mismatch")
        message = EmailMessage()
        message["From"] = self.email_address
        message["To"] = reply["to"]
        message["Subject"] = reply["subject"]
        message["Message-ID"] = make_msgid(domain=self.email_address.split("@", 1)[1])
        if reply.get("in_reply_to"):
            message["In-Reply-To"] = reply["in_reply_to"]
        references = [*reply.get("references", [])]
        if reply.get("in_reply_to") and reply["in_reply_to"] not in references:
            references.append(reply["in_reply_to"])
        if references:
            message["References"] = " ".join(references)
        message.set_content(reply["body"])
        client = None
        try:
            client = self._smtp()
            refused = client.send_message(message)
            if refused:
                raise MailProviderError("QQ邮箱拒绝了部分收件人。", code="recipient_refused")
            result = {
                "provider": self.provider_name,
                "executed": True,
                "status": "sent",
                "message_id": message["Message-ID"],
                "idempotency_key": idempotency_key,
            }
            self._sent[idempotency_key] = result
            return dict(result)
        except MailProviderError:
            raise
        except Exception as exc:
            raise self._safe_error(exc, "发信") from exc
        finally:
            if client is not None:
                try:
                    client.quit()
                except Exception:
                    pass


class QQMailProvider(ImapSmtpMailProvider):
    """使用 QQ 邮箱官方 SSL 服务地址的 Provider。"""

    provider_name = "qq"

    def __init__(self, *, email_address: str, authorization_code: str, **kwargs: Any) -> None:
        account_hash = hashlib.sha256(email_address.lower().encode()).hexdigest()[:12]
        super().__init__(
            account_id=f"qq-{account_hash}",
            email_address=email_address,
            authorization_code=authorization_code,
            imap_host="imap.qq.com",
            imap_port=993,
            smtp_host="smtp.qq.com",
            smtp_port=465,
            **kwargs,
        )
