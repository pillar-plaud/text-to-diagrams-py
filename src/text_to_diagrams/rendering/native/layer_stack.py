"""Layer-stack native renderer。

垂直堆叠 N 个等宽 / 等高的层。layout 完全确定:
- 每层高度 56,层间距 8(视觉上接合)
- 层宽度固定 480,水平居中
- 焦点层戴 brand 色
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import LayerStackContent
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._svg import (
    FONT_SIZE_MONO_SMALL,
    FONT_SIZE_MONO_TINY,
    FONT_SIZE_NAME,
    align4,
    background_block,
    caption_text,
    esc,
    svg_envelope,
    text,
    title_text,
)
from text_to_diagrams.style.tokens import Style

LAYER_W = 480
LAYER_H = 56
LAYER_GAP = 8
TOP_PAD = 64
BOTTOM_PAD = 64
SIDE_PAD = 80
DEFAULT_VIEW_W = 760


def render(spec: DiagramSpec, style: Style) -> str:
    content = LayerStackContent.model_validate(spec.content)
    n = len(content.layers)
    if n == 0:
        raise ValueError("layer-stack 至少需要 1 层")

    view_w = DEFAULT_VIEW_W
    layer_x = (view_w - LAYER_W) // 2
    stack_h = n * LAYER_H + (n - 1) * LAYER_GAP
    view_h = align4(TOP_PAD + stack_h + BOTTOM_PAD)

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # 左侧轴标签(可选)
    if content.axis_label:
        # 旋转 -90 度,中线对齐
        axis_x = layer_x - 24
        axis_y = TOP_PAD + stack_h // 2
        parts.append(
            f'  <text x="{axis_x}" y="{axis_y}" fill="{style["stone"]}" font-size="{FONT_SIZE_MONO_TINY}" '
            f'font-family="{esc(style.mono)}" letter-spacing="0.22em" text-anchor="middle" '
            f'transform="rotate(-90 {axis_x} {axis_y})">{esc(content.axis_label)}</text>'
        )

    # 渲染每层
    for i, layer in enumerate(content.layers):
        y = TOP_PAD + i * (LAYER_H + LAYER_GAP)
        if layer.is_focal:
            fill = style["brand-tint"]
            stroke = style["brand"]
            sw = 1.4
            label_color = style["near-black"]
        else:
            fill = "#ffffff"
            stroke = style["near-black"]
            sw = 1.0
            label_color = style["near-black"]
        parts.append(
            f'  <rect x="{layer_x}" y="{y}" width="{LAYER_W}" height="{LAYER_H}" '
            f'rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
        )

        # 左上序号(焦点层带 · FOCAL 标记,品蓝色)
        ord_text = f"{i + 1:02d}"
        if layer.is_focal:
            ord_text = f"{ord_text} · FOCAL"
        parts.append(
            text(
                x=layer_x + 16,
                y=y + LAYER_H // 2 + 3,
                content=ord_text,
                fill=style["brand"] if layer.is_focal else style["olive"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                weight="600" if layer.is_focal else None,
                letter_spacing=0.15,
                style=style,
            )
        )

        # label 居中
        label_y = y + LAYER_H // 2 + (4 if not layer.sublabel else -2)
        parts.append(
            text(
                x=view_w // 2,
                y=label_y,
                content=layer.label,
                fill=label_color,
                size=FONT_SIZE_NAME,
                family="serif",
                weight="600",
                anchor="middle",
                style=style,
            )
        )
        if layer.sublabel:
            parts.append(
                text(
                    x=view_w // 2,
                    y=label_y + 16,
                    content=layer.sublabel,
                    fill=style["brand"] if layer.is_focal else style["olive"],
                    size=FONT_SIZE_MONO_SMALL,
                    family="mono" if layer.is_focal else "serif",
                    anchor="middle",
                    style=style,
                )
            )

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


CONTENT_SCHEMA = LayerStackContent
