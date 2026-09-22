"""测试邮件分类和路由。Tests for email classification and routing."""

import pytest

from app.mock_data import MOCK_EMAILS
from app.mock_model import MockModel
from app.routing import route_after_triage


@pytest.mark.parametrize(
    ("name", "classification", "risk_level", "route"),
    [
        ("ignore", "IGNORE", "low", "update_memory"),
        ("notify", "NOTIFY", "low", "update_memory"),
        ("draft", "DRAFT", "medium", "suggest_calendar"),
        ("escalate", "ESCALATE", "high", "review_action"),
    ],
)
def test_mock_classification_and_route(name, classification, risk_level, route):
    result = MockModel().classify(MOCK_EMAILS[name])

    assert result.classification == classification
    assert result.risk_level == risk_level
    assert route_after_triage({"classification": classification}) == route


def test_unknown_classification_is_rejected():
    with pytest.raises(ValueError, match="Unsupported classification"):
        route_after_triage({"classification": "UNKNOWN"})
