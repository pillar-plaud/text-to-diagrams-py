"""Metrics block:维度评估网格。auto-fit minmax(180px, 1fr)。

每张卡片显示:label(小标签) + value(主数值大字号) + sublabel(可选)
status 决定 value 文字色(positive/warning/danger/neutral)。
"""

from __future__ import annotations

from text_to_diagrams.summary.models import MetricsBlock
from text_to_diagrams.summary.rendering._html import esc


def render_metrics(block: MetricsBlock) -> str:
    parts: list[str] = []

    parts.append('<div class="panel narrow-block">')

    if block.label:
        parts.append(f'<div class="panel-label">{esc(block.label)}</div>')
    if block.title:
        parts.append(f'<div class="panel-title">{esc(block.title)}</div>')

    parts.append('<div class="metrics-grid">')
    for item in block.items:
        sub_html = ""
        if item.sublabel:
            sub_html = f'<div class="metric-sub">{esc(item.sublabel)}</div>'
        parts.append(
            f'<div class="metric-item">'
            f'<div class="metric-label">{esc(item.label)}</div>'
            f'<div class="metric-value metric-value-{item.status}">{esc(item.value)}</div>'
            f"{sub_html}"
            f"</div>"
        )
    parts.append("</div>")

    parts.append("</div>")
    return "".join(parts)
