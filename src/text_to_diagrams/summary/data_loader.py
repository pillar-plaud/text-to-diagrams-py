"""总结图子包的打包数据访问。

对齐主库 `text_to_diagrams.data` 的写法:用 importlib.resources 读包内文件,
开发模式 + wheel 安装都能拿到。
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

_DATA_PKG = "text_to_diagrams.summary.data"


def _read(name: str) -> str:
    return resources.files(_DATA_PKG).joinpath(name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_summary_design_guide() -> str:
    """summary-design.md 全文。注入到 planner system prompt,作为 single source of truth。"""
    return _read("summary-design.md")
