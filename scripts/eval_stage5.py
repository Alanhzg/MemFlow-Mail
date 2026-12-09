"""阶段5评测：分类与检索的完整指标。

与 ``evaluate_quality.py`` 的区别：后者只报「X/Y 符合标注」，本脚本补齐
混淆矩阵、per-class P/R/F1、macro-F1、precision@k / recall@k，并按
``source``（真实 / 合成）分列统计。

用法：
    uv run python scripts/eval_stage5.py
"""

from __future__ import annotations

import argparse
import gc
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from app.mock_model import MockModel
from app.persistence import SQLiteRepository
from app.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "tests" / "fixtures" / "eval"
BENCH_DIR = ROOT / "docs" / "benchmarks"
LABELS = ["IGNORE", "NOTIFY", "DRAFT", "ESCALATE"]
NO_RECALL = "NO_RECALL"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def classification_metrics(pairs: list[tuple[str, str]]) -> dict:
    """根据 (expected, actual) 计算混淆矩阵与 per-class 指标。"""

    matrix = {exp: Counter() for exp in LABELS}
    for expected, actual in pairs:
        matrix.setdefault(expected, Counter())[actual] += 1

    per_class = {}
    for label in LABELS:
        tp = matrix.get(label, Counter()).get(label, 0)
        fn = sum(v for k, v in matrix.get(label, Counter()).items() if k != label)
        fp = sum(
            matrix.get(other, Counter()).get(label, 0)
            for other in matrix
            if other != label
        )
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "support": tp + fn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    present = [label for label in LABELS if per_class[label]["support"] > 0]
    macro_f1 = (
        sum(per_class[label]["f1"] for label in present) / len(present)
        if present
        else 0.0
    )
    accuracy = (
        sum(1 for e, a in pairs if e == a) / len(pairs) if pairs else 0.0
    )
    high_risk = per_class.get("ESCALATE", {})
    # 该子集没有高风险样本时返回 None，避免把"无样本"误读成"召回为 0"
    high_risk_recall = high_risk.get("recall") if high_risk.get("support") else None
    return {
        "samples": len(pairs),
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class": per_class,
        "confusion": {exp: dict(matrix.get(exp, Counter())) for exp in matrix},
        "high_risk_recall": high_risk_recall,
        "high_risk_false_positive": per_class.get("ESCALATE", {}).get("fp"),
    }


def run_classification() -> dict:
    cases = read_jsonl(EVAL_DIR / "classification.jsonl")
    model = MockModel()

    pairs: list[tuple[str, str]] = []
    by_source: dict[str, list[tuple[str, str]]] = defaultdict(list)
    mismatches = []
    risk_mismatch = []

    for case in cases:
        email = {
            "subject": case["subject"],
            "body": case["body"],
            "precedence": case.get("precedence", ""),
            "list_id": case.get("list_id", ""),
            "list_unsubscribe": case.get("list_unsubscribe", ""),
            "auto_submitted": case.get("auto_submitted", ""),
        }
        result = model.classify(email)
        pair = (case["classification"], result.classification)
        pairs.append(pair)
        by_source[case["source"]].append(pair)
        if pair[0] != pair[1]:
            mismatches.append(
                {
                    "case_id": case["case_id"],
                    "source": case["source"],
                    "subject": case["subject"][:40],
                    "expected": pair[0],
                    "actual": pair[1],
                    "rule": case.get("rule", ""),
                }
            )
        if case["risk_level"] != result.risk_level:
            risk_mismatch.append(
                {
                    "case_id": case["case_id"],
                    "expected": case["risk_level"],
                    "actual": result.risk_level,
                }
            )

    overall = classification_metrics(pairs)
    overall["by_source"] = {
        source: classification_metrics(items) for source, items in by_source.items()
    }
    overall["mismatches"] = mismatches
    overall["risk_level_mismatches"] = risk_mismatch
    overall["annotator_note"] = (
        "当前为单标注者标注，未计算 inter-annotator kappa。"
        "kappa 需要第二位独立标注者，不得用系统输出冒充。"
    )
    return overall


def run_retrieval(db_path: Path, k: int = 3) -> dict:
    """灌入标注记忆，对每个查询计算 precision@k / recall@k。"""

    memories = json.loads((EVAL_DIR / "memories.json").read_text(encoding="utf-8"))
    cases = read_jsonl(EVAL_DIR / "retrieval.jsonl")

    repository = SQLiteRepository(db_path)
    for item in memories:
        repository.upsert_memory(
            memory_id=item["memory_id"],
            user_id="user-demo",
            account_id=None,
            memory_type=item["memory_type"],
            content=item["content"],
            structured_value=item.get("structured_value", {}),
            source_type="fixture",
            source_id=f"eval:{item['memory_id']}",
            confidence=item["confidence"],
            importance=item["importance"],
            status=item["status"],
        )

    tp = fp = fn = 0
    rows = []
    for case in cases:
        found = repository.search_memories(
            user_id="user-demo",
            account_id="account-eval",
            contact=case["contact"],
            query_text=case["query"],
            limit=k,
        )
        actual = {
            item["memory_id"]
            for item in found
            if item.get("evidence_group") == "relevant"
        }
        expected = set(case["expected"])
        hit = actual & expected
        tp += len(hit)
        fp += len(actual - expected)
        fn += len(expected - actual)
        rows.append(
            {
                "case_id": case["case_id"],
                "note": case.get("note", ""),
                "expected": sorted(expected),
                "actual": sorted(actual),
                "ok": actual == expected,
            }
        )

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    no_recall_cases = [c for c in cases if not c["expected"]]
    no_recall_correct = sum(
        1
        for case, row in zip(cases, rows, strict=True)
        if not case["expected"] and not row["actual"]
    )
    return {
        "k": k,
        "samples": len(cases),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "exact_match": sum(1 for row in rows if row["ok"]),
        "no_recall_cases": len(no_recall_cases),
        "no_recall_correct": no_recall_correct,
        "failures": [row for row in rows if not row["ok"]],
        "rows": rows,
    }


def write_markdown(report: dict, path: Path) -> None:
    cls = report["classification"]
    ret = report["retrieval"]
    lines = [
        f"# 阶段5评测报告 · {report['generated_at'][:10]}",
        "",
        f"- 分类用例：{cls['samples']} 条",
        f"- 检索用例：{ret['samples']} 条（k={ret['k']}）",
        "- 标注判据：`docs/benchmarks/labeling_guide.md`",
        "",
        "## 分类整体",
        "",
        "| 指标 | 值 |",
        "|---|---:|",
        f"| 准确率 | {cls['accuracy']} |",
        f"| **macro-F1** | **{cls['macro_f1']}** |",
        f"| 高风险召回 | {cls['high_risk_recall'] if cls['high_risk_recall'] is not None else '无样本'} |",
        f"| 高风险误报数 | {cls['high_risk_false_positive']} |",
        "",
        "## 分类 per-class",
        "",
        "| 类别 | 支持数 | 精确率 | 召回率 | F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for label in LABELS:
        item = cls["per_class"][label]
        lines.append(
            f"| {label} | {item['support']} | {item['precision']} "
            f"| {item['recall']} | {item['f1']} |"
        )

    lines += ["", "## 按来源分列（真实 vs 合成）", "",
              "| 来源 | 样本 | 准确率 | macro-F1 | 高风险召回 |",
              "|---|---:|---:|---:|---:|"]
    for source, item in cls["by_source"].items():
        lines.append(
            f"| {source} | {item['samples']} | {item['accuracy']} "
            f"| {item['macro_f1']} "
            f"| {item['high_risk_recall'] if item['high_risk_recall'] is not None else '无样本'} |"
        )

    lines += ["", "## 混淆矩阵（行=期望，列=实际）", "",
              "| 期望\实际 | " + " | ".join(LABELS) + " |",
              "|---|" + "---:|" * len(LABELS)]
    for expected in LABELS:
        cells = " | ".join(
            str(cls["confusion"].get(expected, {}).get(actual, 0))
            for actual in LABELS
        )
        lines.append(f"| {expected} | {cells} |")

    lines += ["", "## 检索", "",
              "| 指标 | 值 |", "|---|---:|",
              f"| precision@{ret['k']} | {ret['precision']} |",
              f"| recall@{ret['k']} | {ret['recall']} |",
              f"| F1 | {ret['f1']} |",
              f"| 完全匹配 | {ret['exact_match']} / {ret['samples']} |",
              f"| 反例正确（应无召回） | {ret['no_recall_correct']} / {ret['no_recall_cases']} |",
              ""]

    if cls["mismatches"]:
        lines += ["## 分类不一致明细", "", "| 用例 | 来源 | 主题 | 期望 | 实际 | 判据 |",
                  "|---|---|---|---|---|---|"]
        for item in cls["mismatches"]:
            lines.append(
                f"| {item['case_id']} | {item['source']} | {item['subject']} "
                f"| {item['expected']} | {item['actual']} | {item['rule']} |"
            )
        lines.append("")

    if ret["failures"]:
        lines += ["## 检索不一致明细", "", "| 用例 | 说明 | 期望 | 实际 |",
                  "|---|---|---|---|"]
        for row in ret["failures"]:
            lines.append(
                f"| {row['case_id']} | {row['note']} | {row['expected']} | {row['actual']} |"
            )
        lines.append("")

    lines += ["> 标注说明：" + cls["annotator_note"], ""]
    lines += ["> 数据构成：真实样本取自本地邮箱库并脱敏；真实数据全部为平台通知，",
              "> DRAFT / ESCALATE 由合成样本补充，故按来源分列统计。"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=3, help="检索评测的 top-k")
    args = parser.parse_args()

    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    classification = run_classification()

    with TemporaryDirectory(dir=ROOT / "data") as temp_dir:
        retrieval = run_retrieval(Path(temp_dir) / "eval.sqlite3", k=args.k)
        gc.collect()

    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "memory_min_score": Settings().memory_min_score,
        "classification": classification,
        "retrieval": {k: v for k, v in retrieval.items() if k != "rows"},
    }

    stamp = datetime.now().strftime("%Y%m%d")
    base = BENCH_DIR / f"eval_stage5_{stamp}"
    base.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_markdown(report, base.with_suffix(".md"))

    print(f"分类 准确率={classification['accuracy']} macro-F1={classification['macro_f1']}")
    for source, item in classification["by_source"].items():
        print(f"  {source:9s} 样本={item['samples']:2d} 准确率={item['accuracy']} "
              f"macro-F1={item['macro_f1']}")
    print(f"检索 precision@{args.k}={retrieval['precision']} recall@{args.k}={retrieval['recall']}")
    print(f"  完全匹配 {retrieval['exact_match']}/{retrieval['samples']}，"
          f"反例正确 {retrieval['no_recall_correct']}/{retrieval['no_recall_cases']}")
    print(f"报告 {base.with_suffix('.md')}")


if __name__ == "__main__":
    main()
