"""日志脱敏工具。Utilities for redacting sensitive log text."""

import re


_EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|token|authorization|auth_code)\b\s*[:=]\s*[^\s,;]+"
)


def redact_sensitive(text: str) -> str:
    """隐藏邮箱地址以及常见密码、Token 字段。"""

    text = _EMAIL_PATTERN.sub("***@***", text)
    return _SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=***", text)

