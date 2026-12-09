"""评测集与评估器的自检。Guard the evaluation set itself."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.eval_stage5 import LABELS, classification_metrics, run_retrieval  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "tests" / "fixtures" / "eval"
MANIFEST = ROOT / "docs" / "benchmarks" / "holdout_manifest.json"


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_classification_set_size_and_coverage():
    """50 条且四类齐全，否则 macro-F1 的"宏"没有意义。"""

    cases = _jsonl(EVAL_DIR / "classification.jsonl")

    assert len(cases) == 50
    assert {case["classification"] for case in cases} == set(LABELS)


def test_classification_set_declares_source():
    """真实与合成必须可区分，报告中要分列统计。"""

    cases = _jsonl(EVAL_DIR / "classification.jsonl")
    sources = {case["source"] for case in cases}

    assert sources == {"real", "synthetic"}
    # 真实数据全是平台通知，无法覆盖 DRAFT/ESCALATE
    synthetic_labels = {c["classification"] for c in cases if c["source"] == "synthetic"}
    assert {"DRAFT", "ESCALATE"} <= synthetic_labels


def test_real_cases_are_masked():
    """真实样本必须脱敏，不得残留邮箱与长数字。"""

    import re

    cases = [c for c in _jsonl(EVAL_DIR / "classification.jsonl") if c["source"] == "real"]

    for case in cases:
        text = f"{case['subject']} {case['body']}"
        assert not re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text), case["case_id"]
        assert not re.search(r"\b1[3-9]\d{9}\b", text), case["case_id"]


def test_every_case_cites_a_rule_or_explicit_dash():
    cases = _jsonl(EVAL_DIR / "classification.jsonl")

    for case in cases:
        assert case["rule"], f"{case['case_id']} 缺少判据编号"


def test_retrieval_set_size_and_negative_cases():
    """25 条，且反例不少于 5 条，用于验证不会乱召回。"""

    cases = _jsonl(EVAL_DIR / "retrieval.jsonl")

    assert len(cases) == 25
    negatives = [c for c in cases if not c["expected"]]
    assert len(negatives) >= 5


def test_retrieval_expected_ids_exist_in_memories():
    memories = {m["memory_id"] for m in json.loads((EVAL_DIR / "memories.json").read_text(encoding="utf-8"))}

    for case in _jsonl(EVAL_DIR / "retrieval.jsonl"):
        unknown = set(case["expected"]) - memories
        assert not unknown, f"{case['case_id']} 引用了不存在的记忆：{unknown}"


def test_holdout_is_frozen_and_reproducible():
    """留出集必须冻结且哈希可校验，防止被反复调参。"""

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    digest = hashlib.sha256("\n".join(manifest["holdout_ids"]).encode()).hexdigest()[:16]

    assert manifest["frozen"] is True
    assert manifest["manifest_hash"] == digest
    assert manifest["holdout_size"] == len(manifest["holdout_ids"])
    assert manifest["holdout_size"] == 70
    assert manifest["seed"] == 20261209


def test_metrics_reject_fake_perfect_score():
    """评估器本身要可信：故意错分的输入不得得出满分。"""

    pairs = [("NOTIFY", "NOTIFY"), ("NOTIFY", "DRAFT"), ("IGNORE", "DRAFT")]
    metrics = classification_metrics(pairs)

    assert metrics["accuracy"] == pytest.approx(1 / 3, abs=1e-4)
    assert metrics["per_class"]["NOTIFY"]["recall"] == pytest.approx(0.5, abs=1e-4)
    assert metrics["per_class"]["NOTIFY"]["precision"] == pytest.approx(1.0, abs=1e-4)


def test_missing_class_reports_none_not_zero():
    """没有高风险样本时应为 None —— 0.0 会被误读成"召回完全失效"。"""

    metrics = classification_metrics([("NOTIFY", "NOTIFY"), ("IGNORE", "IGNORE")])

    assert metrics["per_class"]["ESCALATE"]["support"] == 0
    assert metrics["high_risk_recall"] is None


def test_retrieval_metrics_on_known_fixture(tmp_path):
    result = run_retrieval(tmp_path / "eval.sqlite3", k=3)

    assert result["samples"] == 25
    assert 0.0 <= result["precision"] <= 1.0
    assert 0.0 <= result["recall"] <= 1.0
    assert result["no_recall_correct"] == result["no_recall_cases"]
