"""Swimlane native renderer。

role × step 网格:左侧 lane 标签栏 + N 列工序。每个格子可空可填。
- lane 高 80,工序格宽 144
- viewBox 自适应:lanes 数决定高,columns 数决定宽
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import SwimlaneContent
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

LANE_LABEL_W = 120  # 左侧 role 栏
COL_W = 160  # 每列宽度
LANE_H = 80
HEADER_H = 32  # 顶部列名
TOP_PAD = 56
BOTTOM_PAD = 64
SIDE_PAD = 40
STEP_W = 128  # 步骤盒
STEP_H = 48


def render(spec: DiagramSpec, style: Style) -> str:
    content = SwimlaneContent.model_validate(spec.content)
    n_cols = len(content.column_labels)
    n_lanes = len(content.lanes)
    if n_cols == 0 or n_lanes == 0:
        raise ValueError("swimlane 至少需要 1 列 + 1 lane")

    # 校验:每个 lane.steps 长度必须等于 n_cols
    for lane in content.lanes:
        if len(lane.steps) != n_cols:
            raise ValueError(
                f"lane '{lane.role}' 有 {len(lane.steps)} 步,与 column_labels 数 {n_cols} 不匹配"
            )

    grid_w = LANE_LABEL_W + n_cols * COL_W
    view_w = align4(SIDE_PAD * 2 + grid_w)
    grid_h = HEADER_H + n_lanes * LANE_H
    view_h = align4(TOP_PAD + grid_h + BOTTOM_PAD)

    grid_x = SIDE_PAD
    grid_y = TOP_PAD

    # lane 是否含焦点 step:用于 lane 行底色 / 上下边线样式
    lane_is_focal = [
        any(s is not None and s.is_focal for s in lane.steps)
        for lane in content.lanes
    ]

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # lane 行底色(最先画,所有内容覆盖其上)
    for i, lane in enumerate(content.lanes):
        lane_y = grid_y + HEADER_H + i * LANE_H
        if lane_is_focal[i]:
            bg_fill = style["brand-tint"]
            bg_opacity = "0.40"
        else:
            bg_fill = style["near-black"]
            bg_opacity = "0.02"
        parts.append(
            f'  <rect x="{grid_x + LANE_LABEL_W}" y="{lane_y}" '
            f'width="{grid_w - LANE_LABEL_W}" height="{LANE_H}" '
            f'fill="{bg_fill}" opacity="{bg_opacity}"/>'
        )

    # 列标题(顶部)
    for j, col in enumerate(content.column_labels):
        x = grid_x + LANE_LABEL_W + j * COL_W + COL_W // 2
        y = grid_y + HEADER_H // 2 + 4
        parts.append(
            text(
                x=x,
                y=y,
                content=col,
                fill=style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                weight="600",
                anchor="middle",
                letter_spacing=0.18,
                style=style,
            )
        )

    # lane 横线分割 + lane 标签 + 步骤
    for i, lane in enumerate(content.lanes):
        lane_y = grid_y + HEADER_H + i * LANE_H

        # 上边线:焦点 lane 用 brand 虚线,其它用 border 实线
        if lane_is_focal[i]:
            top_line_attrs = (
                f'stroke="{style["brand"]}" stroke-width="1" stroke-dasharray="4 3"'
            )
        else:
            top_line_attrs = f'stroke="{style["border"]}" stroke-width="1"'
        parts.append(
            f'  <line x1="{grid_x}" y1="{lane_y}" x2="{grid_x + grid_w}" y2="{lane_y}" '
            f'{top_line_attrs}/>'
        )

        # lane 标签
        parts.append(
            text(
                x=grid_x + 16,
                y=lane_y + LANE_H // 2 + 4,
                content=lane.role,
                fill=style["near-black"],
                size=FONT_SIZE_NAME,
                family="serif",
                weight="600",
                style=style,
            )
        )

        # 步骤间横向连接(画在 box 下层,box 会盖住端点像吸附)
        cell_cy = lane_y + LANE_H // 2
        for j in range(n_cols - 1):
            left = lane.steps[j]
            right = lane.steps[j + 1]
            if left is None or right is None:
                continue
            left_cx = grid_x + LANE_LABEL_W + j * COL_W + COL_W // 2
            right_cx = grid_x + LANE_LABEL_W + (j + 1) * COL_W + COL_W // 2
            x1 = left_cx + STEP_W // 2
            x2 = right_cx - STEP_W // 2
            is_focal_link = left.is_focal or right.is_focal
            conn_color = style["brand"] if is_focal_link else style["olive"]
            conn_w = 1.4 if is_focal_link else 1.0
            parts.append(
                f'  <line x1="{x1}" y1="{cell_cy}" x2="{x2}" y2="{cell_cy}" '
                f'stroke="{conn_color}" stroke-width="{conn_w}"/>'
            )

        # 各步骤盒
        for j, step in enumerate(lane.steps):
            if step is None:
                continue
            cell_cx = grid_x + LANE_LABEL_W + j * COL_W + COL_W // 2
            box_x = cell_cx - STEP_W // 2
            box_y = cell_cy - STEP_H // 2

            if step.is_focal:
                fill = style["brand-tint"]
                stroke = style["brand"]
                sw = 1.4
            else:
                fill = "#ffffff"
                stroke = style["near-black"]
                sw = 1.0
            parts.append(
                f'  <rect x="{box_x}" y="{box_y}" width="{STEP_W}" height="{STEP_H}" '
                f'rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
            )
            label_y = cell_cy + (4 if not step.sublabel else -2)
            parts.append(
                text(
                    x=cell_cx,
                    y=label_y,
                    content=step.label,
                    fill=style["near-black"],
                    size=FONT_SIZE_NAME,
                    family="serif",
                    weight="600",
                    anchor="middle",
                    style=style,
                )
            )
            if step.sublabel:
                parts.append(
                    text(
                        x=cell_cx,
                        y=label_y + 14,
                        content=step.sublabel,
                        fill=style["brand"] if step.is_focal else style["olive"],
                        size=FONT_SIZE_MONO_SMALL,
                        family="mono" if step.is_focal else "serif",
                        anchor="middle",
                        style=style,
                    )
                )

    # 底部边线:若最后一条 lane 是焦点,继续用 brand 虚线
    bottom_y = grid_y + HEADER_H + n_lanes * LANE_H
    if lane_is_focal and lane_is_focal[-1]:
        bottom_line_attrs = (
            f'stroke="{style["brand"]}" stroke-width="1" stroke-dasharray="4 3"'
        )
    else:
        bottom_line_attrs = f'stroke="{style["border"]}" stroke-width="1"'
    parts.append(
        f'  <line x1="{grid_x}" y1="{bottom_y}" x2="{grid_x + grid_w}" y2="{bottom_y}" '
        f'{bottom_line_attrs}/>'
    )
    # 左侧 lane 标签栏分隔线
    parts.append(
        f'  <line x1="{grid_x + LANE_LABEL_W}" y1="{grid_y}" x2="{grid_x + LANE_LABEL_W}" y2="{bottom_y}" '
        f'stroke="{style["border"]}" stroke-width="1"/>'
    )

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


CONTENT_SCHEMA = SwimlaneContent
