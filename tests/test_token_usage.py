"""Token 用量采集与计价。Token usage capture and pricing."""

from __future__ import annotations

from typing import Any

import pytest

from app.deepseek_model import DeepSeekModel
from app.schemas import TokenUsage
from app.settings import Settings


class _FakeResponse:
    """最小化的 httpx.Response 替身。"""

    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import httpx

            request = httpx.Request("POST", "https://example.invalid")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("failed", request=request, response=response)

    def json(self) -> dict[str, Any]:
        return self._payload


def _model(payload: dict[str, Any]) -> DeepSeekModel:
    def post(*_: Any, **__: Any) -> _FakeResponse:
        return _FakeResponse(payload)

    return DeepSeekModel(api_key="test-key", post=post)


def _payload(usage: Any = ...) -> dict[str, Any]:
    body: dict[str, Any] = {
        "choices": [{"message": {"content": "王老师您好，已收到。"}}],
    }
    if usage is not ...:
        body["usage"] = usage
    return body


def test_usage_is_captured_from_response():
    model = _model(_payload({"prompt_tokens": 1200, "completion_tokens": 180, "total_tokens": 1380}))

    result = model.draft({"subject": "进度", "body": "请回复进度"}, [])

    assert result.provider == "deepseek"
    assert result.usage is not None
    assert result.usage.prompt_tokens == 1200
    assert result.usage.completion_tokens == 180
    assert result.usage.total_tokens == 1380


def test_cached_tokens_are_captured_when_present():
    model = _model(
        _payload(
            {
                "prompt_tokens": 900,
                "completion_tokens": 100,
                "total_tokens": 1000,
                "prompt_tokens_details": {"cached_tokens": 640},
            }
        )
    )

    result = model.draft({"subject": "x", "body": "y"}, [])

    assert result.usage is not None
    assert result.usage.cached_tokens == 640


@pytest.mark.parametrize("missing", [..., None, {}, {"prompt_tokens": "abc"}])
def test_missing_usage_is_none_not_zero(missing):
    """无法获知用量时必须为 None —— 0 会让"未调用"看起来像"没花钱"。"""

    model = _model(_payload(missing) if missing is not ... else _payload())

    result = model.draft({"subject": "x", "body": "y"}, [])

    assert result.usage is None


def test_fallback_has_no_usage(mock_model_fallback_case=None):
    """模型异常回退本地模板时没有 Token 消耗，usage 必须为 None。"""

    def post(*_: Any, **__: Any) -> _FakeResponse:
        return _FakeResponse({}, status_code=400)

    model = DeepSeekModel(api_key="test-key", post=post)

    result = model.draft({"subject": "进度", "body": "请回复"}, [])

    assert result.provider == "mock"
    assert result.warning is not None
    assert result.usage is None


def test_mock_model_reports_no_usage():
    from app.mock_model import MockModel

    result = MockModel().draft({"subject": "进度", "body": "请回复"}, [])

    assert result.usage is None


def test_estimate_cost_returns_none_when_price_not_configured():
    settings = Settings(deepseek_price_input_per_1m=0, deepseek_price_output_per_1m=0)

    assert settings.estimate_cost(1000, 200) is None


def test_estimate_cost_computes_from_configured_price():
    settings = Settings(deepseek_price_input_per_1m=1.0, deepseek_price_output_per_1m=2.0)

    # 1000 * 1/1e6 + 200 * 2/1e6 = 0.001 + 0.0004
    assert settings.estimate_cost(1000, 200) == pytest.approx(0.0014)


def test_estimate_cost_needs_both_token_counts():
    settings = Settings(deepseek_price_input_per_1m=1.0, deepseek_price_output_per_1m=2.0)

    assert settings.estimate_cost(None, 200) is None
    assert settings.estimate_cost(1000, None) is None


def test_token_usage_rejects_unknown_fields():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        TokenUsage(unknown_field=1)


def test_stream_metadata_sink_receives_usage_and_memories():
    """流式路径的元数据由模型回传，与一次性生成同源。"""

    from app.mock_model import MockModel

    sink: dict[str, object] = {}
    memories = [
        {"memory_id": "m1", "content": "回复老师时保持简短正式", "evidence_group": "relevant",
         "memory_type": "semantic"},
    ]

    pieces = list(
        MockModel().draft_stream(
            {"subject": "进度", "body": "请回复进度"}, memories, metadata_sink=sink
        )
    )

    assert pieces, "应产出至少一块增量"
    assert "applied_memory_ids" in sink
    assert "usage" in sink
    # Mock 不消耗 Token
    assert sink["usage"] is None


def test_deepseek_stream_parses_usage_from_final_chunk():
    """流式响应最后一帧带 usage 时必须解析出来，否则成本统计会缺口。"""

    import json as jsonlib

    from app.deepseek_model import DeepSeekModel

    frames = [
        'data: ' + jsonlib.dumps({"choices": [{"delta": {"content": "您好"}}]}),
        'data: ' + jsonlib.dumps({"choices": [{"delta": {"content": "，已收到。"}}]}),
        'data: ' + jsonlib.dumps(
            {"choices": [], "usage": {"prompt_tokens": 700, "completion_tokens": 20,
                                      "total_tokens": 720}}
        ),
        "data: [DONE]",
    ]

    class _StreamResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def raise_for_status(self):
            return None

        def iter_lines(self):
            return iter(frames)

    def fake_stream(*args, **kwargs):
        return _StreamResponse()

    model = DeepSeekModel(api_key="k")
    model._stream = fake_stream  # 类型忽略：测试替身

    import app.deepseek_model as mod

    original = mod.httpx.stream
    mod.httpx.stream = fake_stream
    try:
        sink: dict[str, object] = {}
        text = "".join(
            model.draft_stream(
                {"subject": "s", "body": "b"}, [], metadata_sink=sink
            )
        )
    finally:
        mod.httpx.stream = original

    assert text == "您好，已收到。"
    assert sink["usage"] == {
        "prompt_tokens": 700,
        "completion_tokens": 20,
        "total_tokens": 720,
        "cached_tokens": None,
    }
