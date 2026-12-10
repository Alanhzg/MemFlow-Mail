"""节点级耗时计量。Per-node timing for the workflow graph.

`nodes.py` 里的每个节点只负责业务，不关心自己被计了多久。计时在图构建层
用装饰器注入，因此既能保持节点函数纯粹，也不会因为忘记埋点而漏测。

`review_action` 通过 `interrupt()` 中断图执行，中断会抛异常而非正常返回，
因此该节点在"首次暂停"时不会留下耗时——这是刻意的：一个被中断的节点
没有完整的执行时间，记录一个偏小的值会污染分位统计。
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from time import perf_counter
from typing import Any

from app.telemetry import current_trace_id, set_span_attribute, span

# trace_events 用 operator.add 累积，节点通常返回 `{"trace_events": [一条事件]}`。
# 计时结果必须合并进节点自己产出的那条事件，否则轨迹页会出现只有耗时的空节点。
TRACE_KEY = "trace_events"


def _attach_elapsed(result: Any, node: str, elapsed_ms: float) -> Any:
    """把耗时写进节点自己产出的那条轨迹事件。"""

    if not isinstance(result, dict):
        return result
    events = result.get(TRACE_KEY)
    if isinstance(events, list) and events and isinstance(events[-1], dict):
        events[-1]["elapsed_ms"] = round(elapsed_ms, 3)
        return result
    # 节点未产出事件时补一条，保证耗时可见。
    # trace_id 与 _event() 保持一致：启用追踪时补上，否则整条轨迹里会混有
    # 缺少 trace_id 的事件，按 trace 关联时出现空洞。
    event: dict[str, Any] = {
        "node": node,
        "status": "completed",
        "elapsed_ms": round(elapsed_ms, 3),
    }
    event_trace_id = current_trace_id()
    if event_trace_id is not None:
        event["trace_id"] = event_trace_id
    return {**result, TRACE_KEY: [event]}


def with_timing(fn: Callable[..., Any]) -> Callable[..., Any]:
    """包裹图节点：记录耗时，并为其创建 `mail.node.<name>` span。

    追踪关闭时 span 退化为空上下文，不产生任何开销，因此无需在调用处判断。
    """

    node_name = getattr(fn, "__name__", "node")

    @wraps(fn)
    def wrapper(state: Any, *args: Any, **kwargs: Any) -> Any:
        with span(f"mail.node.{node_name}"):
            started = perf_counter()
            result = fn(state, *args, **kwargs)
            elapsed_ms = (perf_counter() - started) * 1000
            set_span_attribute("node.elapsed_ms", round(elapsed_ms, 3))
            return _attach_elapsed(result, node_name, elapsed_ms)

    return wrapper
