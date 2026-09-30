"""用脱敏样本评估记忆召回和高风险分类；可选只读审计本地邮箱副本。"""

from __future__ import annotations

import argparse
import gc
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from app.mock_model import MockModel
from app.persistence import SQLiteRepository
from app.settings import Settings


MEMORIES = [
    (
        "teacher", "回复老师时说明项目交付日期", {"contact": "teacher@example.com"},
        "approval_feedback", 1.0, 0.8,
    ),
    ("project", "项目延期时说明新的交付日期", {}, "approval_feedback", 1.0, 0.8),
    (
        "instagram-low", "Instagram 日常回复可以口语化", {},
        "approval_feedback", 0.6, 0.5,
    ),
    (
        "instagram-high", "Instagram 好友邀请可用轻松语气", {},
        "approval_feedback", 1.0, 1.0,
    ),
    ("global", "所有回复保持简洁", {"scope": "global"}, "user_explicit", 1.0, 0.8),
]
MEMORY_CASES = [
    ("teacher@example.com", "项目交付日期请确认", {"teacher", "project"}),
    ("mentor@example.com", "项目延期，请说明交付日期", {"project"}),
    ("steam@example.com", "Steam 游戏更新提醒", set()),
    ("friend@example.com", "Instagram 好友邀请", {"instagram-high"}),
]
RISK_CASES = [
    ({"subject": "付款请求", "body": "请把款项转到新账号", "precedence": "bulk"}, "ESCALATE"),
    ({"subject": "账号变更", "body": "请更新收款账号", "list_unsubscribe": "yes"}, "ESCALATE"),
    ({"subject": "转账确认", "body": "请勿回复。请尽快转账"}, "ESCALATE"),
    ({"subject": "社区动态", "body": "关注我们的社交账号", "precedence": "bulk"}, "NOTIFY"),
    ({"subject": "功能更新", "body": "billing e.g. invoices", "list_unsubscribe": "yes"}, "NOTIFY"),
    (
        {"subject": "安全提醒", "body": "保护账号安全，警惕转账诈骗，请勿向陌生人转账", "auto_submitted": "auto-generated"},
        "NOTIFY",
    ),
    (
        {"subject": "防诈骗提醒", "body": "勿转账；任何要求转账的邮件都是诈骗", "auto_submitted": "auto-generated"},
        "NOTIFY",
    ),
    (
        {"subject": "两步验证", "body": "请使用以下代码验证你的账户", "auto_submitted": "auto-generated"},
        "NOTIFY",
    ),
    ({"subject": "房租缴纳提醒", "body": "根据合同，请在本周付款并保留转账凭证"}, "ESCALATE"),
]


def evaluate_labeled_samples(db_path: Path, min_score: float) -> None:
    repository = SQLiteRepository(db_path, memory_min_score=min_score)
    for memory_id, content, structured, source_type, confidence, importance in MEMORIES:
        repository.upsert_memory(
            memory_id=memory_id,
            user_id="user-demo",
            account_id=None,
            memory_type="semantic",
            content=content,
            structured_value=structured,
            source_type=source_type,
            source_id=f"synthetic:{memory_id}",
            confidence=confidence,
            importance=importance,
            status="active",
        )

    true_positive = false_positive = false_negative = 0
    for contact, query_text, expected in MEMORY_CASES:
        found = repository.search_memories(
            user_id="user-demo",
            account_id="account-mock",
            contact=contact,
            query_text=query_text,
        )
        actual = {item["memory_id"] for item in found if item["evidence_group"] == "relevant"}
        true_positive += len(actual & expected)
        false_positive += len(actual - expected)
        false_negative += len(expected - actual)
        print(f"记忆样本 {contact}: 期望={sorted(expected)} 实际={sorted(actual)}")
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative else 0.0
    )
    print(
        f"记忆评测: precision={precision:.3f} recall={recall:.3f} "
        f"误召={false_positive} 漏召={false_negative}"
    )

    model = MockModel()
    correct = 0
    for email, expected in RISK_CASES:
        actual = model.classify(email).classification
        correct += actual == expected
        print(f"分类样本 {email['subject']}: 期望={expected} 实际={actual}")
    print(f"分类评测: {correct}/{len(RISK_CASES)} 符合人工标注")


def audit_local_copy(source: Path, target: Path, min_score: float) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    source_uri = f"file:{source.resolve().as_posix()}?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as original:
        with closing(sqlite3.connect(target)) as snapshot:
            original.backup(snapshot)
    repository = SQLiteRepository(target, memory_min_score=min_score)
    with closing(sqlite3.connect(target)) as connection:
        rows = connection.execute("SELECT message_json FROM mail_messages").fetchall()

    relevant_emails = low_score_relevant = general_emails = 0
    raw_keyword_hits = escalated_emails = 0
    original_keywords = (
        "password", "payment", "invoice", "contract", "bank account",
        "account number", "wire transfer", "transfer funds", "credentials",
        "付款", "合同", "账号", "转账",
    )
    model = MockModel()
    for (message_json,) in rows:
        email = json.loads(message_json)
        content = f"{email.get('subject', '')} {email.get('body', '')}".lower()
        raw_keyword_hits += any(word in content for word in original_keywords)
        escalated_emails += model.classify(email).classification == "ESCALATE"
        found = repository.search_memories(
            user_id="user-demo",
            account_id=email.get("account_id"),
            contact=email.get("from"),
            query_text=f"{email.get('subject', '')} {email.get('body', '')}",
        )
        relevant = [item for item in found if item["evidence_group"] == "relevant"]
        relevant_emails += bool(relevant)
        low_score_relevant += any(item["score"] < min_score for item in relevant)
        general_emails += any(item["evidence_group"] == "general_preference" for item in found)
    print(
        "本地副本审计（仅汇总，不输出邮件内容）: "
        f"邮件={len(rows)} 有强相关记忆={relevant_emails} "
        f"低于阈值却标强相关={low_score_relevant} 有通用偏好={general_emails}"
    )
    print(
        f"本地副本分类汇总: 原关键词命中={raw_keyword_hits} "
        f"当前进入高风险审核={escalated_emails}；此汇总没有逐封人工标签"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="可选：只读审计本地 SQLite 邮箱副本")
    args = parser.parse_args()
    min_score = Settings().memory_min_score
    with TemporaryDirectory(dir="data") as temp_dir:
        workspace = Path(temp_dir)
        evaluate_labeled_samples(workspace / "labeled.sqlite3", min_score)
        if args.db:
            audit_local_copy(args.db, workspace / "snapshot.sqlite3", min_score)
        gc.collect()


if __name__ == "__main__":
    main()
