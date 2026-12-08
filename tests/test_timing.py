"""节点计时与基准统计。Node timing and benchmark statistics."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.timing import _attach_elapsed, with_timing  # noqa: E402


def test_elapsed_is_merged_into_existing_event():
    """耗时必须写进节点自己的那条事件，不能另起一条。"""

    def node(state):
        return {"trace_events": [{"node": "demo", "status": "completed", "x": 1}]}

    result = with_timing(node)({})

    assert len(result["trace_events"]) == 1
    event = result["trace_events"][0]
    assert event["node"] == "demo"
    assert event["x"] == 1
    assert isinstance(event["elapsed_ms"], float)
    assert event["elapsed_ms"] >= 0


def test_elapsed_appended_when_node_returns_no_events():
    def node(state):
        return {"draft": "hello"}

    result = with_timing(node)({})

    assert result["draft"] == "hello"
    assert len(result["trace_events"]) == 1
    assert result["trace_events"][0]["elapsed_ms"] >= 0


def test_non_dict_return_is_passed_through():
    def node(state):
        return None

    assert with_timing(node)({}) is None


def test_attach_elapsed_ignores_non_dict_payload():
    assert _attach_elapsed("text", "demo", 1.0) == "text"


def test_elapsed_measures_real_duration():
    import time

    def slow(state):
        time.sleep(0.02)
        return {"trace_events": [{"node": "slow"}]}

    result = with_timing(slow)({})

    assert result["trace_events"][0]["elapsed_ms"] >= 20


def test_graph_nodes_all_produce_elapsed(tmp_path):
    """所有节点都应带上耗时，漏一个就说明包裹遗漏。"""

    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "timing-all"}}
    state = graph.invoke(initial_state(MOCK_EMAILS["draft"], thread_id="timing-all"), config)

    nodes = [event["node"] for event in state["trace_events"]]
    missing = [
        event["node"]
        for event in state["trace_events"]
        if not isinstance(event.get("elapsed_ms"), (int, float))
    ]

    assert nodes[0] == "parse_email"
    # review_action 通过 interrupt 中断，不会正常返回，因此不在暂停快照里
    assert "review_action" not in nodes
    assert missing == [], f"以下节点缺少耗时：{missing}"


@pytest.mark.parametrize(
    ("values", "expected"),
    [([], None), ([5.0], 5.0), ([1.0, 2.0, 3.0], 2.0)],
)
def test_percentile_handles_small_samples(values, expected):
    from scripts.bench_latency import _percentile

    result = _percentile(values, 0.5)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


def test_summary_of_empty_sample():
    from scripts.bench_latency import _summary

    assert _summary([]) == {"count": 0}


def test_summary_percentiles_ordered():
    from scripts.bench_latency import _summary

    stats = _summary([float(n) for n in range(1, 101)])

    assert stats["count"] == 100
    assert stats["p50"] < stats["p90"] < stats["p95"] < stats["p99"]
    assert stats["min"] == 1.0
    assert stats["max"] == 100.0
