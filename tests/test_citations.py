"""草稿引用溯源。

两条规则必须分清，否则会变成"过度声明"：

- 记忆引用来自模型主动回报的 `applied_memory_ids`，可以标为已引用。
- 文档引用只能靠正文是否出现命中词判断，未体现时必须如实标注。
"""

from __future__ import annotations

from app.citations import KIND_DOCUMENT, KIND_MEMORY, build_citations

MEMORY = {
    "memory_id": "mem-1",
    "memory_type": "preference",
    "content": "给老师回复时要使用正式称呼",
    "evidence_group": "relevant",
    "match_reason": "same_contact",
    "status": "active",
}


def test_no_citations_when_nothing_used():
    assert build_citations(
        memories=[], applied_memory_ids=[], documents=[], draft=""
    ) == []


def test_applied_memory_becomes_citation():
    citations = build_citations(
        memories=[MEMORY],
        applied_memory_ids=["mem-1"],
        documents=[],
        draft="老师您好，感谢您的提醒。",
    )

    assert len(citations) == 1
    citation = citations[0]
    assert citation["kind"] == KIND_MEMORY
    assert citation["id"] == "mem-1"
    assert citation["used"] is True
    assert "同一联系人" in citation["reason"]
    assert "强相关记忆" in citation["reason"]
    assert "正式称呼" in citation["snippet"]


def test_retrieved_but_unapplied_memory_is_not_cited():
    """检索到但模型没用，不应出现在引用里——否则等于虚报依据。"""

    citations = build_citations(
        memories=[MEMORY],
        applied_memory_ids=[],
        documents=[],
        draft="收到。",
    )
    assert citations == []


def test_applied_id_missing_from_retrieval_is_marked_unused():
    """模型回报了检索结果里没有的 ID：如实标注，不假装引用存在。"""

    citations = build_citations(
        memories=[MEMORY],
        applied_memory_ids=["mem-ghost"],
        documents=[],
        draft="收到。",
    )

    assert len(citations) == 1
    assert citations[0]["used"] is False
    assert citations[0]["snippet"] is None
    assert "未在本次检索结果中找到" in citations[0]["reason"]


def test_inactive_memory_reason_mentions_status():
    archived = {**MEMORY, "status": "archived"}
    citations = build_citations(
        memories=[archived],
        applied_memory_ids=["mem-1"],
        documents=[],
        draft="老师您好。",
    )
    assert "archived" in citations[0]["reason"]


def test_general_preference_group_is_labelled():
    general = {
        "memory_id": "mem-2",
        "memory_type": "semantic",
        "content": "落款用「此致」",
        "evidence_group": "general_preference",
        "status": "active",
    }
    citations = build_citations(
        memories=[general],
        applied_memory_ids=["mem-2"],
        documents=[],
        draft="此致",
    )
    assert "通用偏好" in citations[0]["reason"]


def test_document_citation_used_when_term_in_draft():
    documents = [
        {
            "path": "docs/refund.md",
            "title": "refund",
            "snippet": "退款需在 7 天内提出",
            "terms": ["退款", "天内"],
        }
    ]
    citations = build_citations(
        memories=[],
        applied_memory_ids=[],
        documents=documents,
        draft="按政策，退款需在 7 天内提出。",
    )

    assert len(citations) == 1
    assert citations[0]["kind"] == KIND_DOCUMENT
    assert citations[0]["used"] is True
    assert "正文包含检索词" in citations[0]["reason"]


def test_document_citation_marked_unused_when_not_reflected():
    """检索到并提供了，但正文完全没体现——必须说清楚，不能说成已引用。"""

    documents = [
        {
            "path": "docs/shipping.md",
            "title": "shipping",
            "snippet": "默认顺丰",
            "terms": ["顺丰", "运费"],
        }
    ]
    citations = build_citations(
        memories=[],
        applied_memory_ids=[],
        documents=documents,
        draft="收到，我会尽快处理。",
    )

    assert citations[0]["used"] is False
    assert "正文未体现" in citations[0]["reason"]


def test_long_memory_content_is_shortened():
    long_memory = {**MEMORY, "content": "很长的偏好" * 100}
    citations = build_citations(
        memories=[long_memory],
        applied_memory_ids=["mem-1"],
        documents=[],
        draft="老师您好。",
    )
    assert citations[0]["snippet"].endswith("…")
    assert len(citations[0]["snippet"]) <= 80


def test_memory_and_document_citations_are_merged_in_order():
    documents = [
        {"path": "docs/refund.md", "title": "refund", "snippet": "片段", "terms": ["退款"]}
    ]
    citations = build_citations(
        memories=[MEMORY],
        applied_memory_ids=["mem-1"],
        documents=documents,
        draft="退款流程如下，老师您好。",
    )

    assert [item["kind"] for item in citations] == [KIND_MEMORY, KIND_DOCUMENT]


def test_single_term_hit_is_not_enough_for_document_use():
    """只命中一个二元词很可能是巧合，不能据此说正文参考了这份资料。"""

    documents = [
        {
            "path": "docs/other.md",
            "title": "other",
            "snippet": "项目复盘模板",
            "terms": ["项目", "复盘", "模板"],
        }
    ]
    citations = build_citations(
        memories=[],
        applied_memory_ids=[],
        documents=documents,
        draft="本周项目进度正常。",
    )

    assert citations[0]["used"] is False
    assert "正文未体现" in citations[0]["reason"]
