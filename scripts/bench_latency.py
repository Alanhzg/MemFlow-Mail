"""延迟与 Token 消耗基准。Latency and token benchmark for the workflow.

指标口径（务必严格遵守，避免把人工等待算进机器耗时）：

    machine_ms        graph.invoke 开始 → 首次 interrupt 返回（不含人工审批等待）
    approval_wait_ms  interrupt → resume 的墙钟差
    end_to_end_ms     machine_ms + approval_wait_ms

简历只允许使用 `machine_ms` 的 p95 —— 它不依赖人的响应速度。

用法：

    # Mock 模型：确定性、无网络、不消耗 Token
    uv run python scripts/bench_latency.py --model mock --emails 100

    # 真实 DeepSeek：需要 .env 配置 API Key，会消耗额度
    uv run python scripts/bench_latency.py --model deepseek --emails 50

输出写入 docs/benchmarks/latency_<model>_<date>.json 与同名 .md。
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import statistics
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.deepseek_model import DeepSeekModel  # noqa: E402
from app.mock_model import MockModel  # noqa: E402
from app.service import MailWorkflowService  # noqa: E402
from app.settings import Settings  # noqa: E402

BENCH_DIR = Path(__file__).resolve().parents[1] / "docs" / "benchmarks"


def _percentile(values: list[float], ratio: float) -> float | None:
    """线性插值分位数；样本为空时返回 None。"""

    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * ratio
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "mean": round(statistics.fmean(values), 3),
        "p50": round(_percentile(values, 0.50) or 0, 3),
        "p90": round(_percentile(values, 0.90) or 0, 3),
        "p95": round(_percentile(values, 0.95) or 0, 3),
        "p99": round(_percentile(values, 0.99) or 0, 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _build_model(kind: str, settings: Settings) -> Any:
    if kind == "mock":
        return MockModel()
    if settings.deepseek_api_key is None:
        raise SystemExit("启用 deepseek 前需要在 .env 配置 MEMFLOW_DEEPSEEK_API_KEY")
    return DeepSeekModel(
        api_key=settings.deepseek_api_key.get_secret_value(),
        model=settings.deepseek_model,
        base_url=settings.deepseek_base_url,
        timeout_seconds=settings.deepseek_timeout_seconds,
    )


def measure_stream_ttft(
    *, model_kind: str, samples: int, db_path: Path
) -> dict[str, Any]:
    """测量流式首字延迟（TTFT）与完整耗时，用于与非流式对比。

    TTFT 是用户"看到第一个字"的时刻，比总耗时更贴近真实体感。
    """

    settings = Settings()
    target = db_path / f"bench-stream-{model_kind}.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            try:
                candidate.unlink()
            except PermissionError:
                pass
    source_db = Path(settings.db_path)
    for suffix in ("", "-wal", "-shm"):
        origin = Path(str(source_db) + suffix)
        if origin.exists():
            shutil.copyfile(origin, Path(str(target) + suffix))
    source_key = Path(settings.credential_key_path)
    if source_key.exists():
        shutil.copyfile(source_key, db_path / "credential.key")

    service = MailWorkflowService(
        target,
        credential_key_path=db_path / "credential.key",
        model=_build_model(model_kind, settings),
    )
    messages = service.list_messages(limit=samples)["items"]

    ttft: list[float] = []
    complete: list[float] = []
    for index, message in enumerate(messages[:samples]):
        started = perf_counter()
        first = None
        for event in service.start_stream(
            message["message_id"],
            thread_id=f"bench-stream-{model_kind}-{index:04d}",
            reprocess=True,
        ):
            if event.get("type") == "draft_delta" and first is None:
                first = (perf_counter() - started) * 1000
            if event.get("type") == "done":
                break
        if first is not None:
            ttft.append(first)
            complete.append((perf_counter() - started) * 1000)

    service.close()
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            try:
                candidate.unlink()
            except PermissionError:
                pass

    return {"ttft_ms": _summary(ttft), "complete_ms": _summary(complete), "samples": len(ttft)}


def run_benchmark(*, model_kind: str, emails: int, db_path: Path, keep: bool) -> dict[str, Any]:
    settings = Settings()
    work_dir = db_path
    work_dir.mkdir(parents=True, exist_ok=True)
    target = work_dir / f"bench-{model_kind}.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            try:
                candidate.unlink()
            except PermissionError:
                pass

    # 从真实库副本取样本：基准必须跑在真实邮件上，否则数字没有意义。
    source_db = Path(settings.db_path)
    if not source_db.exists():
        raise SystemExit(f"找不到源数据库：{source_db}（请先同步邮件）")
    for suffix in ("", "-wal", "-shm"):
        origin = Path(str(source_db) + suffix)
        if origin.exists():
            shutil.copyfile(origin, Path(str(target) + suffix))
    # 凭据密钥跟随副本，避免解密旧账号时失败
    source_key = Path(settings.credential_key_path)
    if source_key.exists():
        shutil.copyfile(source_key, work_dir / "credential.key")

    service = MailWorkflowService(
        target,
        credential_key_path=work_dir / "credential.key",
        model=_build_model(model_kind, settings),
    )
    messages = service.list_messages(limit=min(emails, 100))["items"]
    if not messages:
        raise SystemExit("没有可用邮件样本；请确认 data 目录下的数据库包含邮件")

    machine_ms: list[float] = []
    machine_ms_by_class: dict[str, list[float]] = {}
    node_ms: dict[str, list[float]] = {}
    prompt_tokens: list[int] = []
    completion_tokens: list[int] = []
    fallbacks = 0
    classifications: dict[str, int] = {}

    for index, message in enumerate(messages[:emails]):
        thread_id = f"bench-{model_kind}-{index:04d}"
        started = perf_counter()
        state = service.start(message["message_id"], thread_id=thread_id, reprocess=True)
        elapsed_total = (perf_counter() - started) * 1000
        machine_ms.append(elapsed_total)

        classification = state.get("classification") or "UNKNOWN"
        machine_ms_by_class.setdefault(classification, []).append(elapsed_total)
        classifications[classification] = classifications.get(classification, 0) + 1

        for event in state.get("trace_events", []):
            elapsed = event.get("elapsed_ms")
            if isinstance(elapsed, (int, float)):
                node_ms.setdefault(str(event.get("node")), []).append(float(elapsed))

        usage = (state.get("draft_metadata") or {}).get("usage")
        if isinstance(usage, dict):
            if usage.get("prompt_tokens") is not None:
                prompt_tokens.append(int(usage["prompt_tokens"]))
            if usage.get("completion_tokens") is not None:
                completion_tokens.append(int(usage["completion_tokens"]))
        # 只有"配置了真实模型却回退到本地模板"才算回退。
        # 用 Mock 模型跑基准时 provider 天然是 mock，不能算作回退。
        provider = (state.get("draft_metadata") or {}).get("provider")
        if model_kind != "mock" and provider == "mock" and classification == "DRAFT":
            fallbacks += 1

    drafted = classifications.get("DRAFT", 0)
    avg_prompt = statistics.fmean(prompt_tokens) if prompt_tokens else None
    avg_completion = statistics.fmean(completion_tokens) if completion_tokens else None
    cost = settings.estimate_cost(
        int(avg_prompt) if avg_prompt is not None else None,
        int(avg_completion) if avg_completion is not None else None,
    )

    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": model_kind,
        "model_name": getattr(service.model, "model", None) or "mock",
        "samples": len(machine_ms),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
        },
        "machine_ms": _summary(machine_ms),
        # 按路径拆分：非 DRAFT 路径不含模型调用，是纯系统开销基线
        "machine_ms_by_class": {
            name: _summary(values) for name, values in sorted(machine_ms_by_class.items())
        },
        "node_ms": {node: _summary(values) for node, values in sorted(node_ms.items())},
        "tokens": {
            "prompt": _summary(prompt_tokens),
            "completion": _summary(completion_tokens),
            "per_email_avg": (
                round(avg_prompt + avg_completion, 1)
                if avg_prompt is not None and avg_completion is not None
                else None
            ),
            "samples": len(prompt_tokens),
        },
        "cost_per_email": round(cost, 8) if cost is not None else None,
        "cost_note": (
            "未配置单价（MEMFLOW_DEEPSEEK_PRICE_*_PER_1M 为 0）"
            if cost is None
            else None
        ),
        "fallback": {
            "count": fallbacks,
            "rate": round(fallbacks / drafted, 4) if drafted else None,
            "drafted": drafted,
        },
        "classification": classifications,
    }

    service.close()
    if not keep:
        # 关闭服务后才能释放 sqlite 文件句柄；失败不影响基准结果。
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(target) + suffix)
            if not candidate.exists():
                continue
            try:
                candidate.unlink()
            except PermissionError:
                pass
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    return report


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    machine = report["machine_ms"]
    lines = [
        f"# 延迟基准 · {report['model']} · {report['generated_at'][:10]}",
        "",
        f"- 模型：`{report['model_name']}`（{report['model']}）",
        f"- 样本：{report['samples']} 封",
        f"- 环境：Python {report['environment']['python']} / "
        f"{report['environment']['platform']}",
        "",
        "## 机器处理耗时 machine_ms（不含人工等待）",
        "",
        "| 指标 | 毫秒 |",
        "|---|---:|",
        f"| p50 | {machine.get('p50')} |",
        f"| p90 | {machine.get('p90')} |",
        f"| **p95** | **{machine.get('p95')}** |",
        f"| p99 | {machine.get('p99')} |",
        f"| 均值 | {machine.get('mean')} |",
        f"| 最小 / 最大 | {machine.get('min')} / {machine.get('max')} |",
        "",
        "## 节点耗时 p95（毫秒，降序）",
        "",
        "| 节点 | p50 | p95 | 样本 |",
        "|---|---:|---:|---:|",
    ]
    nodes = sorted(
        report["node_ms"].items(),
        key=lambda item: item[1].get("p95") or 0,
        reverse=True,
    )
    for node, stats in nodes:
        lines.append(
            f"| `{node}` | {stats.get('p50')} | {stats.get('p95')} | {stats.get('count')} |"
        )

    tokens = report["tokens"]
    lines += [
        "",
        "## 按路径拆分（分离模型开销与系统开销）",
        "",
        "| 分类 | 样本 | p50 | p95 |",
        "|---|---:|---:|---:|",
    ]
    for name, stats in report["machine_ms_by_class"].items():
        lines.append(
            f"| {name} | {stats.get('count')} | {stats.get('p50')} | {stats.get('p95')} |"
        )
    lines += [
        "",
        "> 非 DRAFT 路径不调用模型，其耗时即纯系统开销（图执行 + SQLite 检查点写入）。",
        "",
        "## Token 消耗",
        "",
        f"- prompt 均值：{tokens['prompt'].get('mean')}（样本 {tokens['samples']}）",
        f"- completion 均值：{tokens['completion'].get('mean')}",
        f"- **每封平均合计：{tokens['per_email_avg']}**",
        f"- 每封成本：{report['cost_per_email']}"
        + (f"（{report['cost_note']}）" if report["cost_note"] else ""),
        "",
        "## 分类与回退",
        "",
        f"- 分类分布：{report['classification']}",
        f"- 回退：{report['fallback']['count']} / {report['fallback']['drafted']} 封草稿"
        f"（{report['fallback']['rate']}）",
        "",
        "> 口径：`machine_ms` 为 `graph.start` 到首次 interrupt 的耗时，不含人工审批等待。",
    ]
    path.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="MemFlow Mail 延迟与 Token 基准")
    parser.add_argument("--model", choices=["mock", "deepseek"], default="mock")
    parser.add_argument("--emails", type=int, default=100)
    parser.add_argument("--keep-db", action="store_true", help="保留基准数据库以便排查")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument(
        "--stream", action="store_true", help="额外测量流式首字延迟（TTFT）"
    )
    args = parser.parse_args()

    if args.out_dir:
        work = Path(args.out_dir)
    else:
        # 放在项目内而不是系统临时目录：sqlite 句柄在 Windows 上对临时目录更敏感
        work = Path(__file__).resolve().parents[1] / ".bench-tmp"
        work.mkdir(parents=True, exist_ok=True)
    report = run_benchmark(
        model_kind=args.model,
        emails=args.emails,
        db_path=work,
        keep=args.keep_db,
    )

    if args.stream:
        stream_report = measure_stream_ttft(
            model_kind=args.model, samples=min(args.emails, 30), db_path=work
        )
        report["stream"] = stream_report
        print(
            f"流式 TTFT p50={stream_report['ttft_ms'].get('p50')}  "
            f"p95={stream_report['ttft_ms'].get('p95')}  "
            f"完整 p50={stream_report['complete_ms'].get('p50')}"
        )

    stamp = datetime.now().strftime("%Y%m%d")
    base = BENCH_DIR / f"latency_{args.model}_{stamp}"
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    base.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_markdown(report, base.with_suffix(".md"))

    print(f"样本 {report['samples']} 封")
    print(
        f"machine_ms  p50={report['machine_ms'].get('p50')}  "
        f"p95={report['machine_ms'].get('p95')}  p99={report['machine_ms'].get('p99')}"
    )
    print(f"每封 Token  {report['tokens']['per_email_avg']}")
    print(f"输出        {base.with_suffix('.md')}")


if __name__ == "__main__":
    main()
