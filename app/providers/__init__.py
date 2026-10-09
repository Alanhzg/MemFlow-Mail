"""外部服务适配器。Adapters for external services."""

from app.providers.imap_smtp import ImapSmtpMailProvider, NetEaseMailProvider, QQMailProvider, parse_message
from app.providers.mail import MailProvider, MailProviderError, MockMailProvider
from app.providers.calendar import (
    CalendarProvider,
    CalendarProviderError,
    MockCalendarProvider,
)

__all__ = [
    "ImapSmtpMailProvider",
    "MailProvider",
    "MailProviderError",
    "MockMailProvider",
    "CalendarProvider",
    "CalendarProviderError",
    "MockCalendarProvider",
    "QQMailProvider",
    "NetEaseMailProvider",
    "parse_message",
]
