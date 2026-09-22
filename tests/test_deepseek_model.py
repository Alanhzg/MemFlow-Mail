"""测试可选 DeepSeek 草稿模型。Tests for the optional DeepSeek draft model."""

from __future__ import annotations

from typing import Any

import pytest

from app.deepseek_model import DeepSeekModel, ModelProviderError


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload


def test_deepseek_draft_uses_sender_content_and_memory_without_annotation():
    captured: dict[str, Any] = {}

    def fake_post(url: str, **kwargs: Any) -> FakeResponse:
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": "小王你好，周六晚上可以，一起吃饭吧！"
                        }
                    }
                ]
            }
        )

    model = DeepSeekModel(api_key="secret-key", post=fake_post)
    result = model.draft(
        {
            "from_name": "初心不离B",
            "subject": "周末聚餐",
            "body": "这周六晚上要不要一起吃饭？",
        },
        [{"content": "回复朋友时自然、轻松"}],
    )

    prompt = captured["json"]["messages"][1]["content"]
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["json"]["thinking"] == {"type": "disabled"}
    assert "初心不离B" in prompt
    assert "这周六晚上要不要一起吃饭" in prompt
    assert "回复朋友时自然、轻松" in prompt
    assert result.body == "小王你好，周六晚上可以，一起吃饭吧！"
    assert result.provider == "deepseek"
    assert result.warning is None
    assert "已应用偏好" not in result.body


def test_deepseek_error_never_exposes_api_key():
    def bad_post(*args: Any, **kwargs: Any) -> FakeResponse:
        del args, kwargs
        return FakeResponse({})

    model = DeepSeekModel(api_key="never-show-this-key", post=bad_post)
    with pytest.raises(ModelProviderError) as error:
        model.draft({"subject": "测试", "body": "正文"}, [])

    assert "never-show-this-key" not in str(error.value)


def test_deepseek_empty_content_retries_then_uses_safe_fallback():
    calls = 0

    def empty_post(*args: Any, **kwargs: Any) -> FakeResponse:
        nonlocal calls
        del args, kwargs
        calls += 1
        return FakeResponse({"choices": [{"message": {"content": "   "}}]})

    model = DeepSeekModel(api_key="secret-key", post=empty_post)
    result = model.draft(
        {"from_name": "王老师", "subject": "项目进度", "body": "请确认进度。"},
        [],
    )

    assert calls == 2
    assert result.body
    assert result.provider == "mock"
    assert "本地安全模板" in (result.warning or "")
