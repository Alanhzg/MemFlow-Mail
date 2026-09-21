"""外部服务适配器。Adapters for external services."""

from app.providers.imap_smtp import ImapSmtpMailProvider, QQMailProvider, parse_message
from app.providers.mail import MailProvider, MailProviderError, MockMailProvider

__all__ = [
    "ImapSmtpMailProvider",
    "MailProvider",
    "MailProviderError",
    "MockMailProvider",
    "QQMailProvider",
    "parse_message",
]
