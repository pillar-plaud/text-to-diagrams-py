"""打包数据访问。

通过 importlib.resources 读取模板与设计规范,既支持开发模式又支持 wheel 安装。
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

_DATA_PKG = "text_to_diagrams.data"


def _read(name: str) -> str:
    return resources.files(_DATA_PKG).joinpath(name).read_text(encoding="utf-8")


@lru_cache(maxsize=32)
def load_template(diagram_type: str) -> str:
    """读取 templates/<diagram_type>.html 全文。

    注意:文件后缀仍是 .html(因为模板源是 HTML+SVG),但只有 <svg> 块会被消费。
    """
    return _read(f"templates/{diagram_type}.html")


@lru_cache(maxsize=1)
def load_diagrams_catalog() -> str:
    """diagrams.md 的全文,作为 system prompt 的设计规范注入。"""
    return _read("diagrams.md")
