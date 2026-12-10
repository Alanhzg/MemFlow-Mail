"""文档检索接入图之后的端到端行为。

重点验证三件事：
1. 未配置白名单时，链路与之前完全一致（不产生额外 Token、不产生引用）。
2. 配置白名单后，DRAFT 路径会检索并把资料写进 Prompt 与引用。
3. 非 DRAFT 分类不进检索节点——资料只服务于生成草稿。
"""

from __future__ import annotations

from pathlib import Path

from app.graph import build_graph
from app.local_docs import LocalDocStore
from app.mock_data import MOCK_EMAILS, initial_state
from app.mock_model import MockModel


def _run(doc_store, email_key: str = "draft") -> dict:
    graph = build_graph(model=MockModel(), doc_store=doc_store)
    config = {"configurable": {"thread_id": f"docs-{email_key}"}}
    return graph.invoke(
        initial_state(MOCK_EMAILS[email_key], thread_id=f"docs-{email_key}"), config
    )


def _doc_root(tmp_path: Path) -> Path:
    root = tmp_path / "docs"
    root.mkdir()
    # 内容与 MOCK_EMAILS["draft"]（项目进度确认）主题相关，
    # 否则检索不到，测试会变成在验证"检索必然失败"。
    (root / "policy.md").write_text(
        "项目进度与演示版本：演示版本需在周五前提交，接口冻结后不再变更。",
        encoding="utf-8",
    )
    return root


def test_without_whitelist_no_documents_are_retrieved():
    """未配置白名单时检索结果为空，草稿元数据里没有文档引用。"""

    state = _run(None)

    assert state["retrieved_documents"] == []
    citations = state["draft_metadata"]["citations"]
    assert all(item["kind"] != "document" for item in citations)


def test_disabled_store_behaves_like_no_store():
    """空配置的 store 与不传 store 行为一致。"""

    from app.local_docs import build_doc_store

    state = _run(build_doc_store(""))

    assert state["retrieved_documents"] == []
    assert state["draft"], "草稿仍应正常生成"


def test_draft_path_retrieves_documents(tmp_path: Path):
    """DRAFT 路径会检索并把命中结果写入 state。"""

    store = LocalDocStore([_doc_root(tmp_path)])
    state = _run(store)

    documents = state["retrieved_documents"]
    assert documents, "应检索到 policy.md"
    assert documents[0]["title"] == "policy"
    assert "terms" in documents[0]


def test_citations_include_retrieved_document(tmp_path: Path):
    """检索到的文档会出现在引用里，且标注是否体现在正文。"""

    store = LocalDocStore([_doc_root(tmp_path)])
    state = _run(store)

    citations = state["draft_metadata"]["citations"]
    doc_citations = [item for item in citations if item["kind"] == "document"]
    assert len(doc_citations) == 1
    assert "reason" in doc_citations[0]


def test_non_draft_classification_skips_document_node(tmp_path: Path):
    """NOTIFY/IGNORE 不生成草稿，因此不应进入检索节点。"""

    store = LocalDocStore([_doc_root(tmp_path)])
    state = _run(store, email_key="notify")

    assert state["classification"] != "DRAFT"
    assert state.get("retrieved_documents", []) == []


def test_retrieval_failure_does_not_break_draft(tmp_path: Path, monkeypatch):
    """检索抛异常时草稿链路必须继续，只是没有资料。"""

    store = LocalDocStore([_doc_root(tmp_path)])

    def boom(*args, **kwargs):
        raise OSError("磁盘读失败")

    monkeypatch.setattr(store, "search", boom)
    state = _run(store)

    assert state["draft"], "草稿仍应生成"
    assert state["retrieved_documents"] == []


def test_approval_request_carries_citations(tmp_path: Path):
    """审批请求要带上引用，否则审批页看不到依据。"""

    from langgraph.checkpoint.memory import InMemorySaver

    store = LocalDocStore([_doc_root(tmp_path)])
    graph = build_graph(
        model=MockModel(), checkpointer=InMemorySaver(), doc_store=store
    )
    config = {"configurable": {"thread_id": "docs-approval"}}
    state = initial_state(MOCK_EMAILS["draft"], thread_id="docs-approval")

    # 首次 invoke 会在 review_action 的 interrupt 处停下
    graph.invoke(state, config)
    snapshot = graph.get_state(config)
    request = snapshot.tasks[0].interrupts[0].value

    assert "draft_citations" in request
    assert isinstance(request["draft_citations"], list)
