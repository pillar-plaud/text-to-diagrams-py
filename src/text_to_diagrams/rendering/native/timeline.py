"""Timeline native renderer。

水平时间轴 + N 个里程碑事件。事件交替放在轴上 / 轴下避免标签重叠。
- 轴居中,事件等距
- 焦点事件戴 brand 色
- viewBox 宽度按事件数自适应
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import TimelineContent
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._svg import (
    FONT_SIZE_MONO_SMALL,
    FONT_SIZE_MONO_TINY,
    FONT_SIZE_NAME,
    align4,
    background_block,
    caption_text,
    svg_envelope,
    text,
    title_text,
)
from text_to_diagrams.style.tokens import Style

EVENT_SPACING = 160  # 事件间距
SIDE_PAD = 80
TOP_PAD = 64
BOTTOM_PAD = 80
DOT_R = 6
LABEL_OFFSET = 32  # 标签距离轴的距离


def render(spec: DiagramSpec, style: Style) -> str:
    content = TimelineContent.model_validate(spec.content)
    n = len(content.events)
    if n == 0:
        raise ValueError("timeline 至少需要 1 个事件")

    view_w = align4(SIDE_PAD * 2 + (n - 1) * EVENT_SPACING + 80)
    view_w = max(view_w, 720)
    # 轴 y 居中,事件交替上下
    axis_y = TOP_PAD + 80
    view_h = align4(axis_y + 100 + BOTTOM_PAD)

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # 时间轴线
    axis_x_start = SIDE_PAD
    axis_x_end = view_w - SIDE_PAD
    parts.append(
        f'  <line x1="{axis_x_start}" y1="{axis_y}" x2="{axis_x_end}" y2="{axis_y}" '
        f'stroke="{style["olive"]}" stroke-width="1.2"/>'
    )

    # 轴标签(右端)
    if content.axis_label:
        parts.append(
            text(
                x=axis_x_end + 8,
                y=axis_y + 4,
                content=content.axis_label,
                fill=style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                letter_spacing=0.2,
                style=style,
            )
        )

    # 事件 x 坐标
    if n == 1:
        xs = [view_w // 2]
    else:
        spacing = (axis_x_end - axis_x_start) // (n - 1)
        xs = [axis_x_start + i * spacing for i in range(n)]
    xs = [(x // 4) * 4 for x in xs]

    # 渲染事件
    for i, ev in enumerate(content.events):
        x = xs[i]
        is_focal = ev.is_focal
        dot_color = style["brand"] if is_focal else style["olive"]
        text_color = style["near-black"]

        # 圆点(焦点更大)
        r = DOT_R + (2 if is_focal else 0)
        parts.append(
            f'  <circle cx="{x}" cy="{axis_y}" r="{r}" fill="{dot_color}" '
            f'stroke="{style["paper"]}" stroke-width="2"/>'
        )

        # 标签:奇数索引在轴上,偶数在轴下,避免拥挤
        above = (i % 2 == 0)
        if above:
            date_y = axis_y - LABEL_OFFSET - 4
            label_y = date_y - 16
            sub_y = label_y - 14
            connector_y1 = axis_y - r
            connector_y2 = date_y + 4
        else:
            date_y = axis_y + LABEL_OFFSET
            label_y = date_y + 16
            sub_y = label_y + 14
            connector_y1 = axis_y + r
            connector_y2 = date_y - 10

        # 从圆点到日期标签的虚线连接器,焦点用 brand 色加重
        connector_color = style["brand"] if is_focal else style["stone"]
        parts.append(
            f'  <line x1="{x}" y1="{connector_y1}" x2="{x}" y2="{connector_y2}" '
            f'stroke="{connector_color}" stroke-width="1" stroke-dasharray="3 3"/>'
        )

        # date(mono)
        parts.append(
            text(
                x=x,
                y=date_y,
                content=ev.date,
                fill=style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                weight="600",
                anchor="middle",
                letter_spacing=0.15,
                style=style,
            )
        )
        # label
        parts.append(
            text(
                x=x,
                y=label_y,
                content=ev.label,
                fill=text_color,
                size=FONT_SIZE_NAME - 1,  # 11px,事件标签密集时小一档
                family="serif",
                weight="600",
                anchor="middle",
                style=style,
            )
        )
        # sublabel
        if ev.sublabel:
            parts.append(
                text(
                    x=x,
                    y=sub_y,
                    content=ev.sublabel,
                    fill=style["brand"] if is_focal else style["olive"],
                    size=FONT_SIZE_MONO_SMALL,
                    family="serif",
                    anchor="middle",
                    style=style,
                )
            )

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


CONTENT_SCHEMA = TimelineContent
