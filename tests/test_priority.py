from datetime import date

from app.priority import assess_email_priority


def test_due_soon_request_is_high_priority():
    result = assess_email_priority(
        {
            "classification": "DRAFT",
            "risk_level": "medium",
            "email": {"subject": "项目", "body": "请回复"},
            "detected_tasks": [{"due_at": "2026-10-02"}],
        },
        today=date(2026, 9, 30),
    )

    assert result["priority"] == "high"
    assert result["priority_reasons"][0]["code"] == "DUE_SOON"


def test_urgent_language_and_overdue_deadline_are_urgent():
    result = assess_email_priority(
        {
            "classification": "DRAFT",
            "risk_level": "medium",
            "email": {"subject": "紧急确认", "body": "请立即处理"},
            "detected_tasks": [{"due_at": "2026-09-29"}],
        },
        today=date(2026, 9, 30),
    )

    assert result["priority"] == "urgent"
    assert {reason["code"] for reason in result["priority_reasons"]} == {
        "URGENT_LANGUAGE",
        "DUE_TODAY_OR_OVERDUE",
    }


def test_relevant_memory_can_raise_priority_but_background_rule_cannot():
    state = {
        "classification": "DRAFT",
        "risk_level": "medium",
        "email": {"subject": "项目", "body": "请回复项目进度"},
        "detected_tasks": [],
        "retrieved_memories": [
            {
                "memory_id": "teacher-priority",
                "content": "老师邮件视为紧急",
                "evidence_group": "relevant",
            },
            {
                "memory_id": "background",
                "content": "付款邮件紧急处理",
                "evidence_group": "background_rule",
            },
        ],
    }

    result = assess_email_priority(state, today=date(2026, 9, 30))

    assert result["priority"] == "urgent"
    assert result["priority_reasons"] == [
        {
            "code": "MEMORY_PRIORITY_BOOST",
            "label": "已确认记忆要求提高此类邮件的优先级",
            "source_memory_id": "teacher-priority",
        }
    ]


def test_notification_stays_low_without_urgent_evidence():
    result = assess_email_priority(
        {
            "classification": "NOTIFY",
            "risk_level": "low",
            "email": {"subject": "构建完成", "body": "无需回复"},
            "detected_tasks": [],
        },
        today=date(2026, 9, 30),
    )

    assert result["priority"] == "low"
    assert result["priority_reasons"][0]["code"] == "NO_REPLY_REQUIRED"
