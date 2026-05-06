"""Bar chart native renderer。

类目在 x 轴,值在 y 轴。focal item 戴 brand 色,其他 olive。
- 柱宽 = chart_w / n × 0.6,留 40% 间距
- 自动选 y_max 或用 spec 指定
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import BarChartContent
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
    content = BarChartContent.model_validate(spec.content)
    n = len(content.items)
    if n == 0:
        raise ValueError("bar-chart 至少需要 1 个 item")

    y_max = content.y_max or auto_y_max([it.value for it in content.items])
    view_w, view_h = DEFAULT_VIEW_W, DEFAULT_VIEW_H

    # 柱宽与中心点
    slot_w = CHART_W / n
    bar_w = max(8, int(slot_w * 0.6))
    bar_w = (bar_w // 4) * 4

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # y 轴 + grid
    parts.extend(y_axis_grid(y_max, style, n_ticks=4))
    if content.y_label:
        parts.append(y_axis_label(content.y_label, style))

    # 柱子
    baseline_y = CHART_Y + CHART_H
    for i, item in enumerate(content.items):
        slot_cx = align4(CHART_X + slot_w * (i + 0.5))
        bar_x = slot_cx - bar_w // 2
        bar_top = y_to_screen(item.value, y_max)
        bar_h = baseline_y - bar_top
        if item.is_focal:
            fill = style["brand"]
        else:
            fill = style["olive"]
        parts.append(
            f'  <rect x="{bar_x}" y="{bar_top}" width="{bar_w}" height="{bar_h}" '
            f'fill="{fill}"/>'
        )
        # 顶上数值标注
        parts.append(
            text(
                x=slot_cx,
                y=bar_top - 6,
                content=_fmt(item.value),
                fill=style["near-black"] if item.is_focal else style["olive"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                weight="600" if item.is_focal else None,
                anchor="middle",
                style=style,
            )
        )
        # x 轴标签
        parts.append(x_label(item.label, slot_cx, style))

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


def _fmt(v: float) -> str:
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


CONTENT_SCHEMA = BarChartContent
