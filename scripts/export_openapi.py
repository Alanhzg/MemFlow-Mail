"""导出 OpenAPI 文档，供前端生成 TypeScript 类型。

用法：uv run python scripts/export_openapi.py [输出路径]
默认写入 frontend/openapi.json。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app  # noqa: E402


def main(target: str | None = None) -> None:
    path = Path(target or Path(__file__).resolve().parents[1] / "frontend" / "openapi.json")
    schema = create_app().openapi()
    path.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"已导出 OpenAPI -> {path}（{len(schema['paths'])} 个路径）")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
