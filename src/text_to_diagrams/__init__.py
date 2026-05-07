"""text-to-diagrams: 输入 markdown,输出 markdown(原文 + figure 引用)+ 一组 SVG 文件。

也提供"总结图"(Summary Infographic)模式 —— 整篇文本一张 standalone HTML 图,
结论先行,代替阅读散文。两种模式互不干扰,可独立使用。详见 README。
"""

from text_to_diagrams.api import generate_diagrams, generate_diagrams_sync
from text_to_diagrams.models import (
    Anchor,
    DiagramSpec,
    DiagramType,
    GenerationConfig,
    GenerationResult,
    Plan,
    RenderError,
)
from text_to_diagrams.style.tokens import Style
from text_to_diagrams.summary import (
    SummaryConfig,
    SummaryResult,
    SummarySpec,
    generate_summary,
    generate_summary_sync,
)

__all__ = [
    "Anchor",
    "DiagramSpec",
    "DiagramType",
    "GenerationConfig",
    "GenerationResult",
    "Plan",
    "RenderError",
    "Style",
    "SummaryConfig",
    "SummaryResult",
    "SummarySpec",
    "generate_diagrams",
    "generate_diagrams_sync",
    "generate_summary",
    "generate_summary_sync",
]

__version__ = "0.0.1"
