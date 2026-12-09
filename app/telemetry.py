"""链路追踪。Distributed tracing for the mail workflow.

设计约束：

- **默认关闭。** 未启用时使用 NoOp tracer，不初始化 exporter、不开网络连接，
  因此测试与普通运行没有任何额外开销。
- **不替代 trace_events。** ``trace_events`` 面向终端用户（审批页、执行轨迹页），
  记录业务语义；这里的 span 面向开发者与 SRE，记录技术时序。两者通过
  ``trace_id`` 关联，职责不重叠。
- **属性必须脱敏。** 写入 span 的字符串统一过 ``redact_sensitive``，禁止出现
  邮件正文、草稿全文、凭据或邮箱地址。
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.security import redact_sensitive

logger = logging.getLogger(__name__)

# 关闭状态下所有 span 操作退化为空操作
_enabled = False
_tracer: Any = None
_trace_id: str | None = None


def configure_tracing(
    *,
    enabled: bool,
    endpoint: str | None = None,
    service_name: str = "memflow-mail",
    sample_ratio: float = 1.0,
) -> bool:
    """初始化追踪。返回是否真正启用。

    只应在应用启动时调用一次；重复调用会先重置再初始化。
    """

    global _enabled, _tracer

    if not enabled:
        _enabled = False
        _tracer = None
        return False

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
    except ImportError:  # pragma: no cover - 缺少可选依赖时降级
        logger.warning("OpenTelemetry 未安装，追踪保持关闭")
        _enabled = False
        _tracer = None
        return False

    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name}),
        sampler=TraceIdRatioBased(max(0.0, min(1.0, sample_ratio))),
    )
    if endpoint:
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
        )
    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer(service_name)
    _enabled = True
    return True


def tracing_enabled() -> bool:
    return _enabled


def current_trace_id() -> str | None:
    """当前 trace 的 32 位十六进制 ID；未启用或不在 span 内时为 None。"""

    if not _enabled:
        return None
    try:
        from opentelemetry import trace

        context = trace.get_current_span().get_span_context()
        if not context.is_valid:
            return None
        return format(context.trace_id, "032x")
    except Exception:  # pragma: no cover - 追踪不得影响主流程
        return None


def _safe_attributes(attributes: dict[str, Any] | None) -> dict[str, Any]:
    """把字符串属性过一遍脱敏，其余类型原样保留。"""

    if not attributes:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in attributes.items():
        cleaned[key] = redact_sensitive(value) if isinstance(value, str) else value
    return cleaned


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[None]:
    """创建一个 span；追踪关闭时退化为空上下文。

    异常会被记录到 span 后再向上抛出，不影响原有错误处理。
    """

    if not _enabled or _tracer is None:
        yield
        return

    with _tracer.start_as_current_span(name) as current:
        for key, value in _safe_attributes(attributes).items():
            if value is not None:
                current.set_attribute(key, value)
        try:
            yield
        except Exception as exc:
            current.record_exception(exc)
            current.set_attribute("error.type", type(exc).__name__)
            raise


def set_span_attribute(key: str, value: Any) -> None:
    """给当前 span 追加一个属性；追踪关闭时为无操作。"""

    if not _enabled:
        return
    try:
        from opentelemetry import trace

        current = trace.get_current_span()
        if current.get_span_context().is_valid and value is not None:
            current.set_attribute(
                key, redact_sensitive(value) if isinstance(value, str) else value
            )
    except Exception:  # pragma: no cover
        pass
