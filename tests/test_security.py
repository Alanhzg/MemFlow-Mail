"""测试敏感文本脱敏。Tests for sensitive text redaction."""

from app.security import redact_sensitive


def test_sensitive_values_are_redacted():
    raw = "user@example.com password=hunter2 token=abc123"

    redacted = redact_sensitive(raw)

    assert "user@example.com" not in redacted
    assert "hunter2" not in redacted
    assert "abc123" not in redacted
    assert "***@***" in redacted

