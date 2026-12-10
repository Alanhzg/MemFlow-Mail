"""链路追踪。Tracing behaviour with and without export."""

from __future__ import annotations

import pytest

import app.telemetry as telemetry


@pytest.fixture(autouse=True)
def _reset_tracing():
    """每个测试后恢复关闭状态，避免相互污染。"""

    yield
    telemetry.configure_tracing(enabled=False)


def _enable_with_memory_exporter():
    """启用追踪并返回内存 exporter，用于断言 span 结构。

    OpenTelemetry 的全局 TracerProvider 只允许设置一次，因此这里不走
    ``configure_tracing``，而是直接给模块内部的 ``_tracer`` 换一个绑定到
    内存 exporter 的 provider，避免测试之间相互污染。
    """

    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    telemetry._enabled = True
    telemetry._tracer = provider.get_tracer("test")
    telemetry._current_provider = provider  # 供 current_trace_id 使用
    return exporter


def test_disabled_by_default_produces_no_spans():
    """默认关闭：span 是空操作，不产生任何 span。"""

    telemetry.configure_tracing(enabled=False)

    with telemetry.span("mail.run"):
        assert telemetry.current_trace_id() is None

    assert telemetry.tracing_enabled() is False


def test_disabled_span_does_not_hide_exceptions():
    telemetry.configure_tracing(enabled=False)

    with pytest.raises(ValueError), telemetry.span("mail.run"):
        raise ValueError("boom")


def test_enabled_creates_named_span_with_attributes():
    exporter = _enable_with_memory_exporter()

    with telemetry.span("mail.node.parse_email", **{"node.name": "parse_email"}):
        pass

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "mail.node.parse_email"
    assert spans[0].attributes["node.name"] == "parse_email"


def test_span_nesting_shares_trace_id():
    exporter = _enable_with_memory_exporter()

    with telemetry.span("mail.run"):
        outer = telemetry.current_trace_id()
        with telemetry.span("mail.node.triage_email"):
            inner = telemetry.current_trace_id()

    assert outer is not None
    assert outer == inner
    assert len(exporter.get_finished_spans()) == 2


def test_attributes_are_redacted():
    """span 属性不得泄漏邮箱地址等敏感信息。"""

    exporter = _enable_with_memory_exporter()

    with telemetry.span("mail.run", **{"mail.from": "user@example.com"}):
        pass

    attribute = exporter.get_finished_spans()[0].attributes["mail.from"]
    assert "user@example.com" not in attribute
    assert "***@***" in attribute


def test_exception_is_recorded_and_reraised():
    exporter = _enable_with_memory_exporter()

    with pytest.raises(RuntimeError), telemetry.span("mail.node.draft_reply"):
        raise RuntimeError("model failed")

    span_record = exporter.get_finished_spans()[0]
    assert span_record.attributes["error.type"] == "RuntimeError"
    assert span_record.status.status_code.name == "ERROR"


def test_workflow_emits_node_spans(tmp_path):
    """一次 DRAFT 流程应为每个节点产生 span。"""

    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    exporter = _enable_with_memory_exporter()
    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "trace-draft"}}
    graph.invoke(initial_state(MOCK_EMAILS["draft"], thread_id="trace-draft"), config)

    names = [item.name for item in exporter.get_finished_spans()]
    node_spans = [name for name in names if name.startswith("mail.node.")]
    # DRAFT 路径：10 个节点完成 + review_action 在 interrupt 处收尾
    # 其中 retrieve_documents 在未配置文档白名单时是空操作
    assert len(node_spans) == 11
    assert "mail.node.parse_email" in node_spans
    assert "mail.node.draft_reply" in node_spans
    assert "mail.node.review_action" in node_spans
    # 模型调用是 draft_reply 的子 span，不是节点 span
    assert "model.draft" in names


def test_ignore_path_has_no_model_span(tmp_path):
    """IGNORE 路径不调用模型，不应产生 model.draft span。"""

    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    exporter = _enable_with_memory_exporter()
    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "trace-ignore"}}
    graph.invoke(initial_state(MOCK_EMAILS["ignore"], thread_id="trace-ignore"), config)

    names = [item.name for item in exporter.get_finished_spans()]
    assert not any(name.startswith("model.") for name in names)


def test_draft_path_emits_model_span_with_tokens(tmp_path):
    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    exporter = _enable_with_memory_exporter()
    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "trace-model"}}
    graph.invoke(initial_state(MOCK_EMAILS["draft"], thread_id="trace-model"), config)

    model_spans = [s for s in exporter.get_finished_spans() if s.name == "model.draft"]
    assert len(model_spans) == 1
    assert model_spans[0].attributes["model.provider"] == "mock"


def test_trace_events_carry_trace_id_when_enabled():
    """启用追踪时，每个节点事件都带 trace_id 且格式为 32 位十六进制。

    注意：节点 span 之间是兄弟关系而非父子，因此各自有独立的 trace_id。
    需要把整次运行串起来时，应在上层（service 的 mail.run span）取 trace_id。
    """

    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    _enable_with_memory_exporter()
    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "trace-id"}}
    state = graph.invoke(initial_state(MOCK_EMAILS["draft"], thread_id="trace-id"), config)

    events = state["trace_events"]
    assert events, "应产出轨迹事件"
    for event in events:
        trace_id = event.get("trace_id")
        assert trace_id is not None, f"{event.get('node')} 缺少 trace_id"
        assert len(trace_id) == 32 and all(c in "0123456789abcdef" for c in trace_id)


def test_trace_events_omit_trace_id_when_disabled():
    """关闭时不写入 trace_id，避免污染既有契约快照。"""

    from app.graph import build_graph
    from app.mock_data import MOCK_EMAILS, initial_state
    from app.mock_model import MockModel

    telemetry.configure_tracing(enabled=False)
    graph = build_graph(model=MockModel())
    config = {"configurable": {"thread_id": "no-trace"}}
    state = graph.invoke(initial_state(MOCK_EMAILS["draft"], thread_id="no-trace"), config)

    assert all("trace_id" not in event for event in state["trace_events"])
