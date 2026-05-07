"""总结图渲染层。纯 Python,零 LLM,token 驱动。

入口:`render_summary(spec) -> str` 返回完整 standalone HTML 文档。
"""

from text_to_diagrams.summary.rendering.document import render_summary

__all__ = ["render_summary"]
