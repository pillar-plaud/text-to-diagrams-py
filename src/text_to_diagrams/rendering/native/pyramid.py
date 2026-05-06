"""Pyramid / funnel native renderer。

绘制 N 层梯形堆栈。pyramid: 顶尖底宽;funnel: 顶宽底窄。
- 宽度按 layer.value 比例决定;value 全 None 时线性递减
- 焦点层戴 brand 色
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import PyramidContent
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

LAYER_H = 64
TOP_PAD = 64
BOTTOM_PAD = 64
SIDE_PAD = 80
DEFAULT_VIEW_W = 760
APEX_MIN_W = 120  # 顶层最小宽度
BASE_W = 520  # 底层宽度


def render(spec: DiagramSpec, style: Style) -> str:
    content = PyramidContent.model_validate(spec.content)
    n = len(content.layers)
    if n == 0:
        raise ValueError("pyramid 至少需要 1 层")

    # 决定每层宽度
    has_values = all(layer.value is not None for layer in content.layers)
    if has_values:
        # 按 value 等比;最大→BASE_W,其他按比例
        max_val = max(layer.value for layer in content.layers)
        widths = [
            max(APEX_MIN_W, int(layer.value / max_val * BASE_W))
            for layer in content.layers
        ]
    else:
        # 线性递减(顶 APEX_MIN_W → 底 BASE_W)
        if n == 1:
            widths = [BASE_W]
        else:
            step = (BASE_W - APEX_MIN_W) / (n - 1)
            widths = [int(APEX_MIN_W + step * i) for i in range(n)]

    if content.orientation == "funnel":
        widths = list(reversed(widths))

    # 强制 4px 对齐
    widths = [(w // 4) * 4 for w in widths]

    view_w = DEFAULT_VIEW_W
    cx = view_w // 2
    view_h = align4(TOP_PAD + n * LAYER_H + BOTTOM_PAD)

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # 轴标签(左侧)+ 指向"窄端"的小三角箭头
    # pyramid: 窄端在顶 → 箭头朝上;funnel: 窄端在底 → 箭头朝下
    if content.axis_label:
        axis_x = SIDE_PAD - 24
        axis_y = TOP_PAD + (n * LAYER_H) // 2
        parts.append(
            f'  <text x="{axis_x}" y="{axis_y}" fill="{style["stone"]}" font-size="{FONT_SIZE_MONO_TINY}" '
            f'font-family="{esc(style.mono)}" letter-spacing="0.22em" text-anchor="middle" '
            f'transform="rotate(-90 {axis_x} {axis_y})">{esc(content.axis_label)}</text>'
        )

        # 三角:8px 宽,12px 高
        if content.orientation == "funnel":
            # 朝下,放在金字塔底端附近
            apex_y = TOP_PAD + n * LAYER_H + 16
            base_y = apex_y - 12
            tri = f"{axis_x - 4},{base_y} {axis_x + 4},{base_y} {axis_x},{apex_y}"
        else:
            # 朝上,放在金字塔顶端附近
            apex_y = TOP_PAD - 16
            base_y = apex_y + 12
            tri = f"{axis_x - 4},{base_y} {axis_x + 4},{base_y} {axis_x},{apex_y}"
        parts.append(
            f'  <polygon points="{tri}" fill="{style["stone"]}" opacity="0.6"/>'
        )

    # 画每层(梯形)
    for i, layer in enumerate(content.layers):
        y_top = TOP_PAD + i * LAYER_H
        y_bot = y_top + LAYER_H
        w_top = widths[i]
        # 下层宽度:如果是最后一层,梯形底=自身底宽;否则取下一层顶宽
        w_bot = widths[i + 1] if i + 1 < n else w_top

        x_top_l = cx - w_top // 2
        x_top_r = cx + w_top // 2
        x_bot_l = cx - w_bot // 2
        x_bot_r = cx + w_bot // 2

        if layer.is_focal:
            fill = style["brand-tint"]
            stroke = style["brand"]
            sw = 1.4
        else:
            fill = "#ffffff"
            stroke = style["near-black"]
            sw = 1.0

        points = f"{x_top_l},{y_top} {x_top_r},{y_top} {x_bot_r},{y_bot} {x_bot_l},{y_bot}"
        parts.append(
            f'  <polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
        )

        # 中文居中
        label_y = y_top + LAYER_H // 2 + (2 if not layer.sublabel else -4)
        parts.append(
            text(
                x=cx,
                y=label_y,
                content=layer.label,
                fill=style["near-black"],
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
                    x=cx,
                    y=label_y + 16,
                    content=layer.sublabel,
                    fill=style["brand"] if layer.is_focal else style["olive"],
                    size=FONT_SIZE_MONO_SMALL,
                    family="mono",
                    anchor="middle",
                    style=style,
                )
            )

        # 右侧 value 标注
        if layer.value is not None:
            parts.append(
                text(
                    x=x_top_r + 12,
                    y=y_top + LAYER_H // 2 + 4,
                    content=str(layer.value),
                    fill=style["stone"],
                    size=FONT_SIZE_MONO_SMALL,
                    family="mono",
                    style=style,
                )
            )

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


CONTENT_SCHEMA = PyramidContent
