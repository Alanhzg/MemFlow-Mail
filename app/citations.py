"""把「草稿用了什么」整理成可展示的引用列表。

两种引用来源的处理方式不同，必须区分：

- **记忆**：模型通过 ``metadata_sink`` 主动回报 ``applied_memory_ids``，
  这是它自己声明的使用行为，可以标为"已引用"。
- **文档**：注入 Prompt 后无法可靠得知模型是否真的用了。因此只用确定性
  规则判断——草稿正文是否出现该文档的命中词——并把判断方法写进 ``note``。
  不把"已提供参考"说成"已引用"。
"""

from __future__ import annotations

from typing import Any

# 引用类型。前端据此区分图标与文案。
KIND_MEMORY = "memory"
KIND_DOCUMENT = "document"

_MATCH_REASON_LABELS = {
    "same_contact": "同一联系人",
    "related_topic": "相关主题",
    "general_preference": "通用偏好",
    "background_rule": "背景规则",
}

_GROUP_LABELS = {
    "relevant": "强相关记忆",
    "general_preference": "通用偏好",
    "background_rule": "背景规则",
}

_SNIPPET_CHARS = 80


def _shorten(text: str, limit: int = _SNIPPET_CHARS) -> str:
    """压缩过长的记忆内容，保留可辨认的开头。"""

    cleaned = " ".join((text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"


def _memory_citations(
    memories: list[dict[str, Any]], applied_ids: list[str]
) -> list[dict[str, Any]]:
    """按模型声明的 applied_ids 生成记忆引用。"""

    if not applied_ids:
        return []
    by_id = {item.get("memory_id"): item for item in memories or []}
    citations: list[dict[str, Any]] = []
    for memory_id in applied_ids:
        memory = by_id.get(memory_id)
        if memory is None:
            # 模型回报了检索结果里没有的 ID：如实标注，不假装引用存在。
            citations.append(
                {
                    "kind": KIND_MEMORY,
                    "id": memory_id,
                    "title": None,
                    "snippet": None,
                    "used": False,
                    "reason": "模型声明使用了该记忆，但未在本次检索结果中找到",
                }
            )
            continue
        group = memory.get("evidence_group") or "relevant"
        match_reason = memory.get("match_reason")
        reason_parts = [_GROUP_LABELS.get(group, group)]
        if match_reason:
            reason_parts.append(_MATCH_REASON_LABELS.get(match_reason, match_reason))
        if memory.get("status") and memory["status"] != "active":
            reason_parts.append(f"状态为 {memory['status']}")
        citations.append(
            {
                "kind": KIND_MEMORY,
                "id": memory_id,
                "title": memory.get("memory_type"),
                "snippet": _shorten(memory.get("content", "")),
                "used": True,
                "reason": " · ".join(reason_parts),
            }
        )
    return citations


def _document_citations(
    documents: list[dict[str, Any]], draft: str
) -> list[dict[str, Any]]:
    """生成文档引用；是否"真的用了"用正文命中词判定。"""

    if not documents:
        return []
    lowered_draft = (draft or "").lower()
    citations: list[dict[str, Any]] = []
    for doc in documents:
        terms = [term for term in (doc.get("terms") or []) if len(term) >= 2]
        matched = [term for term in terms if term in lowered_draft]
        # 中文按二元切分，单命中一个二元词（如"项目"）很可能是巧合。
        # 要求至少命中两个，才能说正文确实参考了这份资料。
        used = len(matched) >= 2
        citations.append(
            {
                "kind": KIND_DOCUMENT,
                "id": doc.get("path", ""),
                "title": doc.get("title"),
                "snippet": doc.get("snippet"),
                "used": used,
                "reason": (
                    f"正文包含检索词：{'、'.join(matched[:3])}"
                    if used
                    else "已提供给模型参考，正文未体现"
                ),
            }
        )
    return citations


def build_citations(
    *,
    memories: list[dict[str, Any]] | None,
    applied_memory_ids: list[str] | None,
    documents: list[dict[str, Any]] | None,
    draft: str,
) -> list[dict[str, Any]]:
    """合并记忆与文档引用。两者都为空时返回空列表。"""

    return _memory_citations(memories or [], applied_memory_ids or []) + (
        _document_citations(documents or [], draft)
    )
