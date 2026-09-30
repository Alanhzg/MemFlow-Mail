import pytest

from app.tool_registry import TOOL_REGISTRY, build_action_plan, validate_action_plan


@pytest.mark.parametrize(
    ("classification", "expected_tools"),
    [
        (
            "DRAFT",
            [
                "memory.search",
                "policy.check",
                "calendar.detect",
                "model.draft",
                "approval.request",
                "mail.send",
            ],
        ),
        (
            "ESCALATE",
            ["memory.search", "policy.check", "approval.request", "mail.send"],
        ),
        ("NOTIFY", ["audit.record"]),
        ("IGNORE", ["audit.record"]),
    ],
)
def test_plan_selects_minimum_tools_for_classification(classification, expected_tools):
    plan = build_action_plan(
        {"classification": classification, "detected_tasks": [{"title": "示例"}]}
    )

    assert [step["tool"] for step in plan["steps"]] == expected_tools
    assert plan["task_count"] == 1
    validate_action_plan(plan)


def test_every_planned_tool_is_registered_and_external_writes_require_approval():
    for classification in ("DRAFT", "ESCALATE", "NOTIFY", "IGNORE"):
        plan = build_action_plan({"classification": classification})
        for step in plan["steps"]:
            assert step["tool"] in TOOL_REGISTRY
            if step["effect"] == "external_write":
                assert step["requires_approval"] is True
                approval_index = next(
                    index
                    for index, candidate in enumerate(plan["steps"])
                    if candidate["tool"] == "approval.request"
                )
                assert plan["steps"].index(step) > approval_index


def test_plan_validation_rejects_unapproved_external_write():
    plan = build_action_plan({"classification": "DRAFT"})
    plan["steps"][-1]["requires_approval"] = False

    with pytest.raises(ValueError, match="must require approval"):
        validate_action_plan(plan)
