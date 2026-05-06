"""Line chart native renderer。

x_labels 等距,N 条 series 各自连点成线。focal series 用 brand,其他循环 neutral。
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import LineChartContent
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
    FONT_SIZE_MONO_SMALL,
    align4,
    background_block,
    caption_text,
    svg_envelope,
    text,
    title_text,
)
from text_to_diagrams.style.tokens import Style


def _neutral_palette(s: Style) -> list[str]:
    return [s["olive"], s["stone"], s["light-stone"], s["mist"], s["brand-tint"]]


def render(spec: DiagramSpec, style: Style) -> str:
    content = LineChartContent.model_validate(spec.content)
    n_x = len(content.x_labels)
    if n_x < 2:
        raise ValueError("line-chart 至少需要 2 个 x 点")
    for s in content.series:
        if len(s.values) != n_x:
            raise ValueError(f"series '{s.label}' values 长度 {len(s.values)} ≠ x_labels 长度 {n_x}")

    all_vals = [v for s in content.series for v in s.values]
    y_max = content.y_max or auto_y_max(all_vals)

    view_w, view_h = DEFAULT_VIEW_W, DEFAULT_VIEW_H + 40  # 多留点给 legend

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))
    parts.extend(y_axis_grid(y_max, style, n_ticks=4))
    if content.y_label:
        parts.append(y_axis_label(content.y_label, style))

    # x 坐标
    if n_x == 1:
        xs = [CHART_X + CHART_W // 2]
    else:
        step = CHART_W / (n_x - 1)
        xs = [align4(CHART_X + step * i) for i in range(n_x)]

    # 垂直虚线网格(对齐每个数据点)— 画在数据线之下,辅助读图
    grid_top = CHART_Y
    grid_bottom = CHART_Y + CHART_H
    for x in xs:
        parts.append(
            f'  <line x1="{x}" y1="{grid_top}" x2="{x}" y2="{grid_bottom}" '
            f'stroke="{style["border"]}" stroke-width="0.5" stroke-dasharray="3 4"/>'
        )

    palette = _neutral_palette(style)
    palette_idx = 0

    # 画每条线
    for s in content.series:
        if s.is_focal:
            color = style["brand"]
            sw = 1.6
            dot_r = 4
        else:
            color = palette[palette_idx % len(palette)]
            palette_idx += 1
            sw = 1.2
            dot_r = 3

        pts = " ".join(f"{xs[i]},{y_to_screen(s.values[i], y_max)}" for i in range(n_x))
        parts.append(
            f'  <polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{sw}"/>'
        )
        # 散点
        for i in range(n_x):
            parts.append(
                f'  <circle cx="{xs[i]}" cy="{y_to_screen(s.values[i], y_max)}" r="{dot_r}" '
                f'fill="{color}"/>'
            )

    # x 标签
    for i, lbl in enumerate(content.x_labels):
        parts.append(x_label(lbl, xs[i], style))

    # legend(下方)
    legend_y = CHART_Y + CHART_H + 56
    legend_x = CHART_X
    palette_idx = 0
    for s in content.series:
        if s.is_focal:
            color = style["brand"]
        else:
            color = palette[palette_idx % len(palette)]
            palette_idx += 1
        parts.append(
            f'  <line x1="{legend_x}" y1="{legend_y}" x2="{legend_x + 20}" y2="{legend_y}" '
            f'stroke="{color}" stroke-width="2"/>'
        )
        parts.append(
            text(
                x=legend_x + 28,
                y=legend_y + 4,
                content=s.label,
                fill=style["olive"],
                size=FONT_SIZE_MONO_SMALL,
                family="serif",
                style=style,
            )
        )
        # 估算下一段宽度
        legend_x += 28 + len(s.label) * 8 + 24

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


CONTENT_SCHEMA = LineChartContent
