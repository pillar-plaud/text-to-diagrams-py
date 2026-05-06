"""Candlestick native renderer。

公式来自 diagrams.md § 6:
  Up candle (close > open):    fill brand
  Down candle (close < open):  fill stone
  Wick: 1.2px stroke,从 high_y 到 low_y,过 candle 中线
"""

from __future__ import annotations

from text_to_diagrams.content_schemas import CandlestickContent
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.rendering.native._chart import (
    CHART_H,
    CHART_W,
    CHART_X,
    CHART_Y,
    DEFAULT_VIEW_H,
    DEFAULT_VIEW_W,
    x_label,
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
    content = CandlestickContent.model_validate(spec.content)
    n = len(content.candles)
    if n == 0:
        raise ValueError("candlestick 至少需要 1 根 candle")

    # y 轴范围:用 low~high 决定
    lows = [c.low for c in content.candles]
    highs = [c.high for c in content.candles]
    y_min = min(lows)
    y_max_raw = max(highs)
    span = y_max_raw - y_min
    pad = span * 0.1 if span > 0 else 1
    y_lo = y_min - pad
    y_hi = y_max_raw + pad
    y_range = y_hi - y_lo

    def y_screen(v: float) -> int:
        # 与 _chart.y_to_screen 类似,但带偏移
        if y_range <= 0:
            return CHART_Y + CHART_H // 2
        y = CHART_Y + CHART_H - int((v - y_lo) / y_range * CHART_H)
        return (y // 4) * 4

    view_w, view_h = DEFAULT_VIEW_W, DEFAULT_VIEW_H

    parts: list[str] = []
    parts.append(background_block(style, view_w, view_h, with_dots=True))
    parts.append(title_text(spec.title, view_w, style))

    # y 轴 grid(自定义)
    n_ticks = 4
    for i in range(n_ticks + 1):
        v = y_lo + (y_range * i / n_ticks)
        y = y_screen(v)
        parts.append(
            f'  <line x1="{CHART_X}" y1="{y}" x2="{CHART_X + CHART_W}" y2="{y}" '
            f'stroke="{style["border"]}" stroke-width="0.8" stroke-dasharray="3 3"/>'
        )
        parts.append(
            text(
                x=CHART_X - 8,
                y=y + 3,
                content=_fmt(v),
                fill=style["stone"],
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                anchor="end",
                style=style,
            )
        )
    if content.y_label:
        parts.append(y_axis_label(content.y_label, style))

    # candles
    slot_w = CHART_W / n
    body_w = max(4, int(slot_w * 0.5))
    body_w = (body_w // 4) * 4

    for i, c in enumerate(content.candles):
        slot_cx = align4(CHART_X + slot_w * (i + 0.5))
        body_x = slot_cx - body_w // 2
        is_up = c.close >= c.open
        color = style["brand"] if is_up else style["stone"]

        body_top_v = max(c.open, c.close)
        body_bot_v = min(c.open, c.close)
        body_top_y = y_screen(body_top_v)
        body_bot_y = y_screen(body_bot_v)
        body_h = max(2, body_bot_y - body_top_y)

        # wick
        parts.append(
            f'  <line x1="{slot_cx}" y1="{y_screen(c.high)}" x2="{slot_cx}" y2="{y_screen(c.low)}" '
            f'stroke="{color}" stroke-width="1.2"/>'
        )
        # body
        parts.append(
            f'  <rect x="{body_x}" y="{body_top_y}" width="{body_w}" height="{body_h}" '
            f'fill="{color}"/>'
        )
        parts.append(x_label(c.label, slot_cx, style))

    if spec.caption:
        parts.append(caption_text(spec.caption, view_w, view_h, style))

    body = "\n".join(parts)
    return svg_envelope(view_w=view_w, view_h=view_h, body=body)


def _fmt(v: float) -> str:
    if abs(v) >= 100:
        return f"{v:.0f}"
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


CONTENT_SCHEMA = CandlestickContent
