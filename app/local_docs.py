"""本地文档读取：目录白名单 + 关键词检索。

设计要点：模型会幻觉出不存在的路径，也可能被邮件正文诱导去读任意文件
（如 ``C:/Windows/win.ini`` 或 ``../../.env``）。因此所有路径在**读取前**
必须经过 :meth:`LocalDocStore.resolve_within` 校验，越界直接抛
:class:`PermissionError`。这层限制在代码里做，不依赖模型自觉。

白名单为空时整个功能关闭，主链路不受影响。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# 只读取文本类文件。二进制文件即使命中关键词也无法安全注入 Prompt。
ALLOWED_SUFFIXES = frozenset({".md", ".markdown", ".txt", ".rst", ".log"})

# 单文件读取上限，避免把几百 MB 的日志整段塞进 Prompt。
MAX_FILE_BYTES = 512 * 1024

# 检索时最多扫描的文件数，防止白名单指到一个巨大的目录。
MAX_SCAN_FILES = 2000

# 查询词切分：去掉明显无意义的标点与虚词。
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "you", "your", "are", "with", "this", "that", "have",
        "please", "would", "could", "about", "from", "will", "our", "你好", "您好",
        "我们", "你们", "请问", "谢谢", "这个", "那个", "可以", "需要", "麻烦",
    }
)
_ASCII_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


@dataclass(frozen=True)
class DocumentHit:
    """一次检索命中的文档片段。"""

    path: str
    title: str
    snippet: str
    score: float
    terms: list[str] = field(default_factory=list)


def _tokenize(text: str, *, limit: int = 30) -> list[str]:
    """把查询切成去重后的关键词，保持出现顺序。

    中文没有空格，整段中文若当作一个词，检索会退化成"必须原样出现整句"，
    真实场景几乎不可能命中。这里对中文按二元切分（相邻两字），
    对英文按单词切分——不引入分词库，但对中文足够可用。
    """

    raw_tokens: list[str] = [item.lower() for item in _ASCII_RE.findall(text or "")]
    for run in _CJK_RUN_RE.findall(text or ""):
        raw_tokens.extend(run[index : index + 2] for index in range(len(run) - 1))

    seen: list[str] = []
    for token in raw_tokens:
        token = token.strip()
        if len(token) < 2 or token in _STOPWORDS or token in seen:
            continue
        seen.append(token)
        if len(seen) >= limit:
            break
    return seen


class LocalDocStore:
    """把一组目录暴露成只读检索接口，所有路径都要过白名单。"""

    def __init__(
        self,
        roots: list[Path] | list[str] | None = None,
        *,
        max_results: int = 3,
        snippet_chars: int = 160,
    ) -> None:
        self._roots: list[Path] = []
        for raw in roots or []:
            candidate = Path(raw).expanduser()
            try:
                resolved = candidate.resolve()
            except OSError:  # 路径非法时不阻断启动，只跳过
                logger.warning("skip invalid doc root: %s", raw)
                continue
            if resolved.is_dir():
                self._roots.append(resolved)
            else:
                # 配置了不存在的目录是常见笔误，提示但不报错。
                logger.warning("doc root does not exist, ignored: %s", resolved)
        self.max_results = max_results
        self.snippet_chars = snippet_chars

    @property
    def enabled(self) -> bool:
        """白名单为空时功能关闭，调用方据此跳过整条检索链路。"""

        return bool(self._roots)

    @property
    def roots(self) -> list[Path]:
        return list(self._roots)

    def resolve_within(self, raw_path: str | Path) -> Path:
        """校验路径落在白名单目录内，返回解析后的绝对路径。

        ``resolve()`` 会展开符号链接与 ``..``，所以指向白名单外的软链接
        也会在这里被拦下，不需要额外判断。
        """

        if not self._roots:
            raise PermissionError("未配置文档白名单，读取被拒绝")
        candidate = Path(str(raw_path))
        if not candidate.is_absolute():
            candidate = self._roots[0] / candidate
        resolved = candidate.resolve()
        for root in self._roots:
            if resolved == root or resolved.is_relative_to(root):
                return resolved
        raise PermissionError(f"路径不在白名单目录内: {raw_path}")

    def read(self, raw_path: str | Path) -> str:
        """读取白名单内的一篇文档。越界、非文本、超大文件都抛异常。"""

        resolved = self.resolve_within(raw_path)
        if not resolved.is_file():
            raise FileNotFoundError(f"不是可读文件: {resolved}")
        if resolved.suffix.lower() not in ALLOWED_SUFFIXES:
            raise PermissionError(f"不支持的文件类型: {resolved.suffix}")
        if resolved.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"文件超过 {MAX_FILE_BYTES} 字节上限: {resolved}")
        return resolved.read_text(encoding="utf-8", errors="replace")

    def _iter_files(self):
        count = 0
        for root in self._roots:
            for path in sorted(root.rglob("*")):
                if count >= MAX_SCAN_FILES:
                    return
                if not path.is_file():
                    continue
                if path.suffix.lower() not in ALLOWED_SUFFIXES:
                    continue
                # rglob 可能穿过软链接拿到白名单外的文件，这里再校验一次。
                try:
                    self.resolve_within(path)
                except PermissionError:
                    continue
                count += 1
                yield path

    def search(self, query: str, limit: int | None = None) -> list[DocumentHit]:
        """按关键词命中数排序返回文档片段；无白名单或查询无词时返回空。"""

        if not self.enabled:
            return []
        terms = _tokenize(query)
        if not terms:
            return []
        wanted = limit if limit is not None else self.max_results
        hits: list[DocumentHit] = []
        for path in self._iter_files():
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:  # 单文件读取失败不应中断整轮检索
                continue
            lowered = text.lower()
            matched = [term for term in terms if term in lowered]
            if not matched:
                continue
            # 标题命中加权：文档名往往比正文更能代表主题。
            title_bonus = sum(1 for term in matched if term in path.stem.lower())
            score = len(matched) + 0.5 * title_bonus
            hits.append(
                DocumentHit(
                    path=str(path),
                    title=path.stem,
                    snippet=self._snippet(text, matched[0]),
                    score=round(score, 3),
                    terms=matched,
                )
            )
        hits.sort(key=lambda item: (-item.score, item.path))
        return hits[:wanted]

    def _snippet(self, text: str, term: str) -> str:
        """截取命中词附近的一段文本，避免整篇塞进响应。"""

        lowered = text.lower()
        index = lowered.find(term)
        if index < 0:
            return text[: self.snippet_chars].replace("\n", " ").strip()
        start = max(0, index - self.snippet_chars // 2)
        end = min(len(text), index + self.snippet_chars // 2)
        return text[start:end].replace("\n", " ").strip()


def build_doc_store(roots_raw: str | None, *, max_results: int = 3) -> LocalDocStore:
    """从逗号分隔的配置字符串构造 store；空值表示功能关闭。"""

    roots = [item.strip() for item in (roots_raw or "").split(",") if item.strip()]
    return LocalDocStore([Path(item) for item in roots], max_results=max_results)
