"""text-to-diagrams: 输入 markdown,输出 markdown(原文 + figure 引用)+ 一组 SVG 文件。"""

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

__all__ = [
    "Anchor",
    "DiagramSpec",
    "DiagramType",
    "GenerationConfig",
    "GenerationResult",
    "Plan",
    "RenderError",
    "Style",
    "generate_diagrams",
    "generate_diagrams_sync",
]

__version__ = "0.0.1"
