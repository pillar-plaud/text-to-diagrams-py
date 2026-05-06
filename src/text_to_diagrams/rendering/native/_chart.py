"""图表类(bar/line/donut/waterfall/candlestick)共享的轴 + 格线工具。

公式来自 diagrams.md § 6:
- 默认 y 轴 max=140, chart-height=280, scale=2
- 基线 y=320(viewBox 0 0 640 380 时)

我们的画布更灵活,但保留 "scale = chart_h / y_max" 的核心思想。
"""

from __future__ import annotations

from text_to_diagrams.rendering.native._svg import (
    FONT_SIZE_MONO_TINY,
    esc,
    text,
)
from text_to_diagrams.style.tokens import Style

# 标准图表布局
CHART_W = 720  # 数据区宽度
CHART_H = 260  # 数据区高度
CHART_X = 96  # 数据区左上 x(给 y 轴标签留空间)
CHART_Y = 56  # 数据区左上 y
DEFAULT_VIEW_W = 880
DEFAULT_VIEW_H = 420  # = CHART_Y + CHART_H + 标签 + caption 空间


def y_to_screen(value: float, y_max: float) -> int:
    """value(0~y_max)→ 屏幕 y 坐标。"""
    if y_max <= 0:
        return CHART_Y + CHART_H
    y = CHART_Y + CHART_H - int(value / y_max * CHART_H)
    return (y // 4) * 4  # 4px 对齐


def auto_y_max(values: list[float]) -> float:
    """自动取上界:max * 1.15,向上取整到"看着舒服"的数。"""
    if not values:
        return 100.0
    raw = max(values) * 1.15
    if raw <= 0:
        return 100.0
    # 向上取整到 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000 ...
    import math

    magnitude = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 5, 10):
        candidate = mult * magnitude
        if candidate >= raw:
            return float(candidate)
    return raw


def y_axis_grid(y_max: float, style: Style, n_ticks: int = 4) -> list[str]:
    """画 y 轴的虚线刻度 + 标签。"""
    parts: list[str] = []
    for i in range(n_ticks + 1):
        v = y_max * i / n_ticks
        y = y_to_screen(v, y_max)
        # 虚线网格
        parts.append(
            f'  <line x1="{CHART_X}" y1="{y}" x2="{CHART_X + CHART_W}" y2="{y}" '
            f'stroke="{style["border"]}" stroke-width="0.8" stroke-dasharray="3 3"/>'
        )
        # 刻度标签
        parts.append(
            text(
                x=CHART_X - 8,
                y=y + 3,
                content=_format_y(v),
                fill=style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                anchor="end",
                style=style,
            )
        )
    # x 基线(实线)
    baseline_y = CHART_Y + CHART_H
    parts.append(
        f'  <line x1="{CHART_X}" y1="{baseline_y}" x2="{CHART_X + CHART_W}" y2="{baseline_y}" '
        f'stroke="{style["olive"]}" stroke-width="1"/>'
    )
    return parts


def _format_y(v: float) -> str:
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


def y_axis_label(label: str, style: Style) -> str:
    """y 轴名称(纵向,左侧)。"""
    x = CHART_X - 64
    y = CHART_Y + CHART_H // 2
    return (
        f'  <text x="{x}" y="{y}" fill="{style["stone"]}" font-size="{FONT_SIZE_MONO_TINY}" '
        f'font-family="{esc(style.mono)}" letter-spacing="0.22em" text-anchor="middle" '
        f'transform="rotate(-90 {x} {y})">{esc(label)}</text>'
    )


def x_label(text_str: str, x: int, style: Style) -> str:
    """x 轴下方的类目标签。"""
    return text(
        x=x,
        y=CHART_Y + CHART_H + 18,
        content=text_str,
        fill=style["stone"],
        size=FONT_SIZE_MONO_TINY,
        family="mono",
        anchor="middle",
        letter_spacing=0.1,
        style=style,
    )
