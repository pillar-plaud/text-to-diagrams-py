"""Waterfall native renderer。

公式: 累计 running_total,每步 delta 决定柱的方向与位置。
- 正贡献(delta>0):brand 色,从上方下落到 running_total
- 负贡献(delta<0):stone 色,从 running_total 下落
- 合计柱(is_total=True):从 0 到 running_total,olive 色
- 相邻柱间用虚线连接顶点
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import WaterfallContent
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._chart import (
    CHART_H,
    CHART_W,
    CHART_X,
    CHART_Y,
    DEFAULT_VIEW_H,
    DEFAULT_VIEW_W,
    auto_y_max,
    x_label,
    y_axis_grid,
    y_axis_label,
    y_to_screen,
)
from text_to_diagrams.rendering.native._svg import (
    FONT_SIZE_MONO_TINY,
    align4,
    background_block,
    caption_text,
    svg_envelope,
    text,
    title_text,
)
from text_to_diagrams.style.tokens import Style


def render(spec: DiagramSpec, style: Style) -> str:
    content = WaterfallContent.model_validate(spec.content)
    n = len(content.steps)
    if n == 0:
        raise ValueError("waterfall 至少需要 1 步")

    # 算累计高度
    running = 0.0
    tops = []
    bottoms = []
    for step in content.steps:
        if step.is_total:
            tops.append(running)
            bottoms.append(0.0)
        else:
            new = running + step.delta
            tops.append(max(running, new))
            bottoms.append(min(running, new))
            running = new
    y_max = max(max(tops), abs(min(bottoms))) * 1.15
    y_max = max(y_max, 1.0)

    view_w, view_h = DEFAULT_VIEW_W, DEFAULT_VIEW_H

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))
    parts.extend(y_axis_grid(y_max, style, n_ticks=4))
    if content.y_label:
        parts.append(y_axis_label(content.y_label, style))

    slot_w = CHART_W / n
    bar_w = max(8, int(slot_w * 0.55))
    bar_w = (bar_w // 4) * 4

    # 用 running 重新走一遍画柱子和连线
    running = 0.0
    prev_top_y = None
    prev_x_right = None

    for i, step in enumerate(content.steps):
        slot_cx = align4(CHART_X + slot_w * (i + 0.5))
        bar_x = slot_cx - bar_w // 2
        if step.is_total:
            top_v = running
            bot_v = 0.0
            color = style["olive"]
        else:
            new = running + step.delta
            top_v = max(running, new)
            bot_v = min(running, new)
            color = style["brand"] if step.delta >= 0 else style["stone"]
            running = new
        top_y = y_to_screen(top_v, y_max)
        bot_y = y_to_screen(bot_v, y_max)
        bar_h = max(4, bot_y - top_y)
        parts.append(
            f'  <rect x="{bar_x}" y="{top_y}" width="{bar_w}" height="{bar_h}" '
            f'fill="{color}"/>'
        )

        # 柱顶虚线连接到上一柱顶
        if prev_top_y is not None and prev_x_right is not None:
            parts.append(
                f'  <line x1="{prev_x_right}" y1="{prev_top_y}" x2="{bar_x}" y2="{top_y}" '
                f'stroke="{style["light-stone"]}" stroke-width="0.8" stroke-dasharray="3 3"/>'
            )
        prev_top_y = top_y
        prev_x_right = bar_x + bar_w

        # 顶上数值
        delta_str = _fmt_delta(step.delta if not step.is_total else top_v, step.is_total)
        parts.append(
            text(
                x=slot_cx,
                y=top_y - 6,
                content=delta_str,
                fill=style["near-black"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                weight="600",
                anchor="middle",
                style=style,
            )
        )
        parts.append(x_label(step.label, slot_cx, style))

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


def _fmt_delta(v: float, is_total: bool) -> str:
    if is_total:
        return f"={_fmt(v)}"
    sign = "+" if v >= 0 else ""
    return f"{sign}{_fmt(v)}"


def _fmt(v: float) -> str:
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


CONTENT_SCHEMA = WaterfallContent
