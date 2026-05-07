"""HTML 拼接的最小工具集。

只暴露:
- `esc(s)`:HTML 文本转义
- `cls(*names)`:把 truthy class 名拼成 class="a b c"

设计上不引入模板引擎(jinja 等),保持子包零额外依赖,纯字符串拼接,审计成本极低。
"""

from __future__ import annotations

from html import escape
from typing import Any


def esc(s: Any) -> str:
    """HTML 文本转义。None → 空串。"""
    if s is None:
        return ""
    return escape(str(s), quote=True)


def cls(*names: str | None) -> str:
    """把若干 class 名拼成 class="a b c";None / 空串自动跳过。"""
    return " ".join(n for n in names if n)
