"""阶段3分层记忆验收测试。Acceptance tests for stage 3 hierarchical memory."""

from fastapi.testclient import TestClient

from app.graph import build_graph
from app.main import create_app
from app.mock_data import initial_state
from app.mock_model import MockModel
from app.nodes import apply_memory_rules
from app.persistence import SQLiteRepository
from app.schemas import TriageResult
from app.service import MailWorkflowService
from app.settings import Settings


def _approval_state(thread_id: str, feedback: str) -> dict:
    """构造不依赖外部 API 的确定性审批结果。"""

    return {
        "user_id": "user-demo",
        "account_id": "account-mock",
        "thread_id": thread_id,
        "email": {
            "message_id": f"mail-{thread_id}",
            "from": "teacher@example.com",
            "from_name": "王老师",
            "subject": "项目进度",
        },
        "classification": "DRAFT",
        "risk_level": "medium",
        "draft": "王老师您好，项目正在推进。",
        "approval": {"decision": "approve", "feedback": feedback},
    }


def test_four_memory_types_are_structurally_distinct(tmp_path):
    with MailWorkflowService(tmp_path / "memory.sqlite3") as service:
        service.start("mock-001", thread_id="four-types")
        pending = service.repository.list_memories(account_id="account-mock")
        assert any(item["memory_type"] == "session" for item in pending)

        service.resume(
            "four-types",
            {"decision": "approve", "feedback": "回复老师时先说明完成日期"},
        )
        memories = service.repository.list_memories(account_id="account-mock")

    assert {"session", "semantic", "episodic", "procedural"} <= {
        item["memory_type"] for item in memories
    }
    assert all(isinstance(item["structured_value"], dict) for item in memories)


def test_retrieves_historical_case_for_same_contact(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    repository.upsert_memory(
        memory_id="history-teacher",
        user_id="user-demo",
        account_id="account-mock",
        memory_type="episodic",
        content="曾回复王老师项目延期，并给出新的交付日期。",
        structured_value={"contact": "teacher@example.com", "subject": "项目延期"},
        source_type="approval",
        source_id="approval:old-thread:episode",
        confidence=1.0,
        importance=0.7,
        status="active",
    )

    results = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="请确认项目交付日期",
    )

    found = next(item for item in results if item["memory_id"] == "history-teacher")
    assert found["structured_value"]["contact"] == "teacher@example.com"
    assert found["score"] > 1.0


def test_repeated_feedback_increases_confidence_and_evidence(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    repository.create_candidate_memory(_approval_state("feedback-1", "回复老师时先说明完成日期"))
    first = repository.list_memories(
        account_id="account-mock", memory_type="semantic", status="candidate"
    )[0]

    repository.create_candidate_memory(_approval_state("feedback-2", "回复老师时先说明完成日期"))
    second = repository.get_memory(first["memory_id"])

    assert first["confidence"] == 0.4
    assert second["confidence"] > first["confidence"]
    assert second["evidence_count"] == 2
    assert second["version"] == 2


def test_memory_can_be_edited_disabled_and_deleted(tmp_path):
    repository = SQLiteRepository(tmp_path / "memory.sqlite3")
    created = repository.create_explicit_memory(
        user_id="user-demo",
        account_id="account-mock",
        memory_type="semantic",
        content="回复保持简洁",
    )
    edited = repository.update_memory(
        created["memory_id"], content="回复保持简洁并给出日期", status="inactive"
    )
    repository.delete_memory(created["memory_id"])

    assert edited["version"] == 2
    assert edited["status"] == "inactive"
    assert repository.list_memories(account_id="account-mock") == []
    assert repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact=None,
        query_text="日期",
    ) == []


def test_approval_exposes_used_memory_and_source(tmp_path):
    with MailWorkflowService(tmp_path / "memory.sqlite3") as service:
        service.start("mock-001", thread_id="memory-evidence")
        task = service.repository.get_approval("memory-evidence")

    evidence = task["request"]["memory_evidence"]
    assert evidence
    assert {"memory_id", "memory_type", "content", "source_type", "source_id"} <= evidence[0].keys()


def test_mock_draft_changes_when_relevant_memory_is_disabled(tmp_path):
    app = create_app(tmp_path / "memory-draft-api.sqlite3", model=MockModel())
    with TestClient(app) as client:
        with_memory = client.post("/api/runs", json={"email_id": "mock-001"})
        first_run = with_memory.json()
        client.post(
            f"/api/approvals/{first_run['thread_id']}/decision",
            json={"decision": "reject"},
        )
        client.patch("/api/memories/mem-001", json={"status": "inactive"})
        without_memory = client.post(
            "/api/runs", json={"email_id": "mock-001", "reprocess": True}
        )

    assert with_memory.status_code == 201
    assert first_run["state"]["draft"].startswith("尊敬的王老师：")
    assert first_run["state"]["draft_metadata"]["applied_memory_ids"] == ["mem-001"]
    assert without_memory.status_code == 201
    assert without_memory.json()["state"]["draft"].startswith("王老师，您好！")
    assert without_memory.json()["state"]["draft_metadata"]["applied_memory_ids"] == []


def test_memory_crud_api(tmp_path):
    app = create_app(tmp_path / "api.sqlite3", model=MockModel())
    with TestClient(app) as client:
        created = client.post(
            "/api/memories",
            json={
                "memory_type": "semantic",
                "content": "给老师的回复使用正式语气",
                "scope": "account",
            },
        )
        assert created.status_code == 201
        memory_id = created.json()["memory_id"]

        updated = client.patch(
            f"/api/memories/{memory_id}",
            json={"content": "给老师的回复简短且正式", "status": "inactive"},
        )
        assert updated.status_code == 200
        assert updated.json()["version"] == 2
        assert updated.json()["status"] == "inactive"

        deleted = client.delete(f"/api/memories/{memory_id}")
        assert deleted.status_code == 204
        visible_ids = {item["memory_id"] for item in client.get("/api/memories").json()["items"]}
        assert memory_id not in visible_ids


def test_retrieval_excludes_irrelevant_contact_and_candidate(tmp_path):
    repository = SQLiteRepository(tmp_path / "relevance.sqlite3")
    for memory_id, contact, status, content in [
        ("same-contact", "teacher@example.com", "active", "回复时简短正式并说明交付日期"),
        ("other-contact", "landlord@example.com", "active", "回复房东时确认房租和维修安排"),
        ("related-topic", "mentor@example.com", "active", "项目延期时给出新的交付日期"),
        ("candidate-contact", "teacher@example.com", "candidate", "回复时先说明交付日期"),
    ]:
        repository.upsert_memory(
            memory_id=memory_id,
            user_id="user-demo",
            account_id="account-mock",
            memory_type="semantic",
            content=content,
            structured_value={"contact": contact},
            source_type="fixture",
            source_id=f"fixture:{memory_id}",
            confidence=1.0,
            importance=0.7,
            status=status,
        )

    results = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="请确认项目交付日期",
    )
    by_id = {item["memory_id"]: item for item in results}

    assert "same-contact" in by_id
    assert by_id["same-contact"]["match_reason"] == "same_contact"
    assert by_id["same-contact"]["evidence_group"] == "relevant"
    assert "other-contact" not in by_id
    assert "related-topic" not in by_id
    assert "candidate-contact" not in by_id


def test_contactless_feedback_needs_relevance_and_explicit_preference_is_separate(tmp_path):
    repository = SQLiteRepository(tmp_path / "contactless.sqlite3")
    for memory_id, content, source_type, structured, confidence in [
        (
            "instagram-feedback",
            "Instagram 日常回复可以口语化",
            "approval_feedback",
            {},
            0.8,
        ),
        (
            "project-feedback",
            "项目延期时说明新的交付日期",
            "approval_feedback",
            {},
            1.0,
        ),
        (
            "explicit-global",
            "回复保持简洁",
            "user_explicit",
            {"scope": "global"},
            1.0,
        ),
    ]:
        repository.upsert_memory(
            memory_id=memory_id,
            user_id="user-demo",
            account_id=None,
            memory_type="semantic",
            content=content,
            structured_value=structured,
            source_type=source_type,
            source_id=f"fixture:{memory_id}",
            confidence=confidence,
            importance=0.8,
            status="active",
        )

    unrelated = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="steam@example.com",
        query_text="Steam 账户通知：您的游戏已更新",
    )
    by_id = {item["memory_id"]: item for item in unrelated}
    assert "instagram-feedback" not in by_id
    assert "project-feedback" not in by_id
    assert by_id["explicit-global"]["evidence_group"] == "general_preference"

    related = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="项目延期，请说明交付日期",
    )
    by_id = {item["memory_id"]: item for item in related}
    assert by_id["project-feedback"]["evidence_group"] == "relevant"
    assert by_id["project-feedback"]["score"] >= repository.memory_min_score


def test_memory_score_setting_controls_retrieval(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMFLOW_MEMORY_MIN_SCORE", "1.4")
    configured = Settings(_env_file=None)
    assert configured.memory_min_score == 1.4

    db_path = tmp_path / "threshold.sqlite3"
    repository = SQLiteRepository(db_path, memory_min_score=configured.memory_min_score)
    repository.upsert_memory(
        memory_id="related-topic",
        user_id="user-demo",
        account_id="account-mock",
        memory_type="semantic",
        content="项目延期时说明新的交付日期",
        structured_value={},
        source_type="approval_feedback",
        source_id="fixture:related-topic",
        confidence=1.0,
        importance=0.8,
        status="active",
    )
    query = {
        "user_id": "user-demo",
        "account_id": "account-mock",
        "contact": "teacher@example.com",
        "query_text": "项目延期，请说明交付日期",
    }
    assert not repository.search_memories(**query)

    lower_threshold = SQLiteRepository(db_path, memory_min_score=1.2)
    assert lower_threshold.search_memories(**query)[0]["memory_id"] == "related-topic"

    app = create_app(tmp_path / "configured.sqlite3")
    with TestClient(app) as client:
        assert client.app.state.workflow_service.repository.memory_min_score == 1.4


def test_procedural_memory_is_returned_as_background_rule(tmp_path):
    repository = SQLiteRepository(tmp_path / "rules.sqlite3")
    rule = repository.create_explicit_memory(
        user_id="user-demo",
        account_id=None,
        memory_type="procedural",
        content="涉及付款或账号变更时必须人工确认",
    )

    results = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="friend@example.com",
        query_text="周末一起吃饭",
    )
    found = next(item for item in results if item["memory_id"] == rule["memory_id"])

    assert found["structured_value"]["rule_code"] == "SENSITIVE_ACTION_REQUIRES_REVIEW"
    assert found["evidence_group"] == "background_rule"
    assert found["match_reason"] == "background_rule"


def test_background_rule_does_not_escalate_social_account_mention():
    result = apply_memory_rules(
        {
            "email": {
                "subject": "社区动态",
                "body": "欢迎关注我们的社交账号，查看更新。",
            },
            "classification": "DRAFT",
            "retrieved_memories": [
                {
                    "memory_id": "policy",
                    "content": "账号变更必须人工确认",
                    "structured_value": {
                        "rule_code": "SENSITIVE_ACTION_REQUIRES_REVIEW"
                    },
                }
            ],
        }
    )

    assert result["applied_rules"] == []
    assert "classification" not in result


def test_escalate_path_retrieves_memory_evidence(tmp_path):
    with MailWorkflowService(tmp_path / "escalate.sqlite3") as service:
        service.start("mock-004", thread_id="escalate-evidence")
        task = service.repository.get_approval("escalate-evidence")

    evidence = task["request"]["memory_evidence"]
    assert evidence
    assert any(
        item["evidence_group"] == "background_rule"
        and item["source_type"] == "system_policy"
        for item in evidence
    )


def test_candidate_memory_does_not_participate_until_confirmed(tmp_path):
    repository = SQLiteRepository(tmp_path / "candidate.sqlite3")
    repository.create_candidate_memory(
        _approval_state("candidate-source", "回复老师时先说明完成日期")
    )
    before = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="请确认项目交付日期",
    )
    stored = repository.list_memories(
        account_id="account-mock", memory_type="semantic", status="candidate"
    )[0]
    confirmed = repository.update_memory(stored["memory_id"], status="active")
    after = repository.search_memories(
        user_id="user-demo",
        account_id="account-mock",
        contact="teacher@example.com",
        query_text="请确认项目交付日期",
    )

    assert stored["memory_id"] not in {item["memory_id"] for item in before}
    assert confirmed["confidence"] >= 0.8
    assert stored["memory_id"] in {item["memory_id"] for item in after}


def test_session_memory_is_audit_only_and_never_recalled(tmp_path):
    with MailWorkflowService(tmp_path / "session.sqlite3") as service:
        service.start("mock-001", thread_id="session-audit")
        session = service.repository.list_memories(
            account_id="account-mock", memory_type="session"
        )[0]
        recalled = service.retrieve_memories(
            "user-demo",
            "account-mock",
            {
                "from": "teacher@example.com",
                "subject": "项目进度确认",
                "body": "请确认周五交付",
            },
        )

    assert session["structured_value"]["run_status"] == "pending_approval"
    assert session["memory_id"] not in {item["memory_id"] for item in recalled}


def test_procedural_rule_can_elevate_risk_inside_graph():
    class AlwaysDraftModel(MockModel):
        def classify(self, email):
            del email
            return TriageResult(
                classification="DRAFT",
                risk_level="medium",
                reason="测试模型未识别风险",
            )

    rule = {
        "memory_id": "explicit-sensitive-rule",
        "memory_type": "procedural",
        "content": "涉及收款账号调整时必须人工确认",
        "structured_value": {
            "rule_code": "SENSITIVE_ACTION_REQUIRES_REVIEW",
        },
        "source_type": "user_explicit",
        "source_id": "user:explicit-sensitive-rule",
        "status": "active",
        "score": 1.0,
        "evidence_group": "background_rule",
        "match_reason": "background_rule",
    }
    email = {
        "message_id": "rule-driven-risk",
        "account_id": "account-mock",
        "from": "vendor@example.com",
        "subject": "收款信息调整",
        "body": "后续请使用新的收款方式。",
    }
    graph = build_graph(
        model=AlwaysDraftModel(),
        memory_reader=lambda *_args: [rule],
    )
    result = graph.invoke(
        initial_state(email, thread_id="rule-driven-risk"),
        config={"configurable": {"thread_id": "rule-driven-risk"}},
    )

    assert result["classification"] == "ESCALATE"
    assert result["risk_level"] == "high"
    assert result["applied_rules"][0]["rule_code"] == "SENSITIVE_ACTION_REQUIRES_REVIEW"
    assert "draft" not in result
    assert result["plan"]["classification"] == "ESCALATE"
    assert "model.draft" not in [step["tool"] for step in result["plan"]["steps"]]
    assert [event["node"] for event in result["trace_events"]] == [
        "parse_email",
        "triage_email",
        "extract_tasks",
        "plan_actions",
        "retrieve_memory",
        "apply_memory_rules",
        "revise_plan",
        "assess_priority",
    ]


def test_ignore_path_skips_memory_retrieval():
    def unexpected_reader(*_args):
        raise AssertionError("IGNORE 邮件不应检索记忆")

    graph = build_graph(memory_reader=unexpected_reader)
    result = graph.invoke(
        initial_state(
            {
                "message_id": "ignore-no-recall",
                "account_id": "account-mock",
                "from": "offers@example.com",
                "subject": "限时优惠广告",
                "body": "全场五折，立即退订。",
            },
            thread_id="ignore-no-recall",
        ),
        config={"configurable": {"thread_id": "ignore-no-recall"}},
    )

    assert result["classification"] == "IGNORE"
    assert "retrieved_memories" not in result
