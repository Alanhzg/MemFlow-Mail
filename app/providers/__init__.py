"""外部服务适配器。Adapters for external services."""

from app.providers.mail import MailProvider, MockMailProvider

__all__ = ["MailProvider", "MockMailProvider"]

