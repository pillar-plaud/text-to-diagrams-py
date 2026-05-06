"""Native renderer 注册表。

每种类型对应一个 (render_fn, content_schema_class) 元组。dispatcher 看到 spec.type
在表里就走 native;没在就 fallback 到 LLM。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from text_to_diagrams.rendering.native import (
    bar_chart,
    candlestick,
    donut_chart,
    layer_stack,
    line_chart,
    pyramid,
    swimlane,
    timeline,
    tree,
    waterfall,
)

if TYPE_CHECKING:
    from pydantic import BaseModel

    from text_to_diagrams.models import DiagramSpec
    from text_to_diagrams.style.tokens import Style

RenderFn = Callable[["DiagramSpec", "Style"], str]

NATIVE_RENDERERS: dict[str, tuple[RenderFn, type["BaseModel"]]] = {
    "tree": (tree.render, tree.CONTENT_SCHEMA),
    "layer-stack": (layer_stack.render, layer_stack.CONTENT_SCHEMA),
    "pyramid": (pyramid.render, pyramid.CONTENT_SCHEMA),
    "timeline": (timeline.render, timeline.CONTENT_SCHEMA),
    "swimlane": (swimlane.render, swimlane.CONTENT_SCHEMA),
    "bar-chart": (bar_chart.render, bar_chart.CONTENT_SCHEMA),
    "line-chart": (line_chart.render, line_chart.CONTENT_SCHEMA),
    "donut-chart": (donut_chart.render, donut_chart.CONTENT_SCHEMA),
    "waterfall": (waterfall.render, waterfall.CONTENT_SCHEMA),
    "candlestick": (candlestick.render, candlestick.CONTENT_SCHEMA),
}


def is_native(diagram_type: str) -> bool:
    return diagram_type in NATIVE_RENDERERS


def native_types() -> list[str]:
    return sorted(NATIVE_RENDERERS.keys())


def llm_types() -> list[str]:
    """所有 17 种里非 native 的"""
    from text_to_diagrams.models import ALL_DIAGRAM_TYPES

    native = set(NATIVE_RENDERERS.keys())
    return [t for t in ALL_DIAGRAM_TYPES if t not in native]
