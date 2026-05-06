"""Donut chart native renderer。

公式来自 diagrams.md § 6:
  cx=300 cy=200 R=136 r=76, clockwise from -90°
  outer_x = cx + R × cos(deg × π/180)
  outer_y = cy + R × sin(deg × π/180)
  large-arc=1 当 segment > 180°
"""

from __future__ import annotations

import math

from text_to_diagrams.content_schemas import DonutChartContent
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._svg import (
    FONT_SIZE_MONO_SMALL,
    FONT_SIZE_MONO_TINY,
    FONT_SIZE_NAME,
    FONT_SIZE_TITLE,
    align4,
    background_block,
    caption_text,
    svg_envelope,
    text,
    title_text,
)
from text_to_diagrams.style.tokens import Style

VIEW_W = 720
VIEW_H = 460
CX = 240
CY = 240
R_OUTER = 136
R_INNER = 76


def _ring_arc_path(start_deg: float, end_deg: float) -> str:
    """从 start→end(顺时针)的扇环 path。"""

    def pt(r: float, deg: float) -> tuple[float, float]:
        rad = deg * math.pi / 180
        return (CX + r * math.cos(rad), CY + r * math.sin(rad))

    x1o, y1o = pt(R_OUTER, start_deg)
    x2o, y2o = pt(R_OUTER, end_deg)
    x1i, y1i = pt(R_INNER, end_deg)
    x2i, y2i = pt(R_INNER, start_deg)
    large = 1 if end_deg - start_deg > 180 else 0
    return (
        f"M {x1o:.2f},{y1o:.2f} "
        f"A {R_OUTER},{R_OUTER} 0 {large} 1 {x2o:.2f},{y2o:.2f} "
        f"L {x1i:.2f},{y1i:.2f} "
        f"A {R_INNER},{R_INNER} 0 {large} 0 {x2i:.2f},{y2i:.2f} "
        f"Z"
    )


def _neutral_palette(s: Style) -> list[str]:
    return [s["olive"], s["stone"], s["light-stone"], s["mist"], s["brand-tint"]]


def render(spec: DiagramSpec, style: Style) -> str:
    content = DonutChartContent.model_validate(spec.content)
    if not content.slices:
        raise ValueError("donut-chart 至少需要 1 片")

    parts: list[str] = []
    parts.append(background_block(style, VIEW_W, VIEW_H, with_dots=True))
    parts.append(title_text(spec.title, VIEW_W, style))

    # 画扇环
    angle = -90.0
    palette = _neutral_palette(style)
    palette_idx = 0
    legend_entries = []

    for slc in content.slices:
        sweep = slc.percentage * 3.6
        if sweep <= 0:
            continue
        end_angle = angle + sweep
        if slc.is_focal:
            fill = style["brand"]
        else:
            fill = palette[palette_idx % len(palette)]
            palette_idx += 1
        path = _ring_arc_path(angle, end_angle)
        parts.append(
            f'  <path d="{path}" fill="{fill}" stroke="{style["paper"]}" stroke-width="2"/>'
        )
        legend_entries.append((slc.label, slc.percentage, fill, slc.is_focal))
        angle = end_angle

    # 中心标签
    if content.center_label:
        parts.append(
            text(
                x=CX,
                y=CY + 6 if not content.center_sublabel else CY - 4,
                content=content.center_label,
                fill=style["near-black"],
                size=FONT_SIZE_TITLE + 4,
                family="serif",
                weight="600",
                anchor="middle",
                style=style,
            )
        )
    if content.center_sublabel:
        parts.append(
            text(
                x=CX,
                y=CY + 18,
                content=content.center_sublabel,
                fill=style["stone"],
                size=FONT_SIZE_MONO_SMALL,
                family="mono",
                anchor="middle",
                style=style,
            )
        )

    # 右侧 legend
    legend_x = 480
    legend_y = 80
    for label, pct, color, is_focal in legend_entries:
        parts.append(
            f'  <rect x="{legend_x}" y="{legend_y - 8}" width="14" height="14" '
            f'fill="{color}" rx="2"/>'
        )
        parts.append(
            text(
                x=legend_x + 22,
                y=legend_y + 4,
                content=label,
                fill=style["near-black"] if is_focal else style["olive"],
                size=FONT_SIZE_NAME - 1,
                family="serif",
                weight="600" if is_focal else None,
                style=style,
            )
        )
        parts.append(
            text(
                x=legend_x + 22,
                y=legend_y + 18,
                content=f"{pct:g}%",
                fill=style["brand"] if is_focal else style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                style=style,
            )
        )
        legend_y += 36

    if spec.caption:
        parts.append(caption_text(spec.caption, VIEW_W, VIEW_H, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=VIEW_W, view_h=VIEW_H, body=body)


CONTENT_SCHEMA = DonutChartContent
