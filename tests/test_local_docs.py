"""目录白名单与本地文档检索。

安全边界靠代码而非模型自觉，因此这里的重点是**越界必须失败**：
绝对越界路径、`../` 逃逸、指向白名单外的符号链接，三种都要拦下。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.local_docs import (
    ALLOWED_SUFFIXES,
    MAX_FILE_BYTES,
    LocalDocStore,
    build_doc_store,
)


@pytest.fixture()
def doc_root(tmp_path: Path) -> Path:
    """构造一个带真实内容的白名单目录。"""

    root = tmp_path / "docs"
    root.mkdir()
    (root / "refund.md").write_text(
        "# 退款政策\n\n退款需在签收后 7 天内提出，超过时间需要人工审批。",
        encoding="utf-8",
    )
    (root / "shipping.md").write_text(
        "# 发货说明\n\n默认使用顺丰快递，偏远地区需要额外确认运费。",
        encoding="utf-8",
    )
    (root / "ignored.pdf").write_bytes(b"%PDF-1.4 binary")
    return root


def test_empty_roots_disables_feature():
    """未配置白名单时功能关闭，不报错也不返回结果。"""

    store = build_doc_store("")
    assert store.enabled is False
    assert store.search("退款") == []


def test_disabled_store_rejects_read():
    store = build_doc_store("")
    with pytest.raises(PermissionError):
        store.read("docs/refund.md")


def test_nonexistent_root_is_ignored(tmp_path: Path):
    """配置了不存在的目录时跳过而不是启动失败。"""

    store = build_doc_store(str(tmp_path / "missing"))
    assert store.enabled is False


def test_search_returns_ranked_hits(doc_root: Path):
    store = LocalDocStore([doc_root])
    hits = store.search("退款 时间")

    assert hits, "应命中至少一篇"
    assert Path(hits[0].path).name == "refund.md"
    assert "退款" in hits[0].terms
    # 只读文本类文件，PDF 不参与检索
    assert all(Path(hit.path).suffix in ALLOWED_SUFFIXES for hit in hits)


def test_search_skips_query_without_tokens(doc_root: Path):
    """没有有效查询词时直接返回空，避免全量返回所有文档。"""

    store = LocalDocStore([doc_root])
    assert store.search("的 了 是") == []


def test_read_inside_whitelist(doc_root: Path):
    store = LocalDocStore([doc_root])
    content = store.read(doc_root / "refund.md")
    assert "7 天内" in content


def test_read_rejects_absolute_path_outside_whitelist(doc_root: Path):
    """绝对路径越界必须被拒绝——这是最直接的攻击面。"""

    store = LocalDocStore([doc_root])
    with pytest.raises(PermissionError):
        store.read("C:/Windows/win.ini")


def test_read_rejects_parent_escape(doc_root: Path):
    """`../` 逃逸必须被拒绝。"""

    store = LocalDocStore([doc_root])
    with pytest.raises(PermissionError):
        store.read(doc_root / ".." / "secret.md")


def test_read_rejects_symlink_escape(doc_root: Path, tmp_path: Path):
    """白名单内的软链接指向外部时也必须被拒绝。

    `resolve()` 会展开链接，因此越界链接解析后落在白名单外，可被拦下。
    Windows 上创建符号链接需要权限，无权限时跳过而不是误判为通过。
    """

    outside = tmp_path / "outside.md"
    outside.write_text("机密内容", encoding="utf-8")
    link = doc_root / "link.md"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境无法创建符号链接")

    store = LocalDocStore([doc_root])
    with pytest.raises(PermissionError):
        store.read(link)


def test_read_rejects_unsupported_suffix(doc_root: Path):
    store = LocalDocStore([doc_root])
    with pytest.raises(PermissionError):
        store.read(doc_root / "ignored.pdf")


def test_read_rejects_oversized_file(doc_root: Path):
    """超过上限的文件拒绝读取，避免把巨型日志塞进 Prompt。"""

    big = doc_root / "big.txt"
    big.write_text("x" * (MAX_FILE_BYTES + 10), encoding="utf-8")
    store = LocalDocStore([doc_root])
    with pytest.raises(ValueError):
        store.read(big)


def test_read_missing_file(doc_root: Path):
    store = LocalDocStore([doc_root])
    with pytest.raises(FileNotFoundError):
        store.read(doc_root / "not-there.md")


def test_multiple_roots_are_all_readable(tmp_path: Path):
    """多个白名单目录都可用。"""

    first = tmp_path / "a"
    second = tmp_path / "b"
    first.mkdir()
    second.mkdir()
    (first / "one.md").write_text("第一份 退款", encoding="utf-8")
    (second / "two.md").write_text("第二份 退款", encoding="utf-8")

    store = LocalDocStore([first, second])
    names = {Path(hit.path).name for hit in store.search("退款")}
    assert names == {"one.md", "two.md"}


def test_search_does_not_escape_through_nested_symlink_dir(doc_root: Path, tmp_path: Path):
    """扫描目录时穿过软链接目录也不能读到白名单外的文件。"""

    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "leak.md").write_text("不该被检索到的 退款 内容", encoding="utf-8")
    try:
        (doc_root / "nested").symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境无法创建目录符号链接")

    store = LocalDocStore([doc_root])
    paths = {Path(hit.path).resolve() for hit in store.search("退款")}
    assert all(not path.is_relative_to(outside_dir.resolve()) for path in paths)
