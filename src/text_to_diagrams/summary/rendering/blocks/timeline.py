"""Timeline block:横向阶段轴。每个节点 = 日期 + 标签 + 关键事件。

布局策略:用 CSS grid `repeat(auto-fit, minmax(140px, 1fr))`,节点之间有"细线 + 圆点"
作为时间轴。is_focal=True 的节点用 brand 色高亮。
"""

from __future__ import annotations

from text_to_diagrams.summary.models import TimelineBlock
from text_to_diagrams.summary.rendering._html import cls, esc


def render_timeline(block: TimelineBlock) -> str:
    parts: list[str] = []

    parts.append('<div class="panel wide-block">')

    if block.label:
        parts.append(f'<div class="panel-label">{esc(block.label)}</div>')
    if block.title:
        parts.append(f'<div class="panel-title">{esc(block.title)}</div>')

    parts.append('<div class="timeline">')
    for phase in block.phases:
        phase_cls = cls("timeline-phase", "timeline-phase-focal" if phase.is_focal else None)
        detail_html = ""
        if phase.detail:
            detail_html = f'<div class="timeline-detail">{esc(phase.detail)}</div>'
        parts.append(
            f'<div class="{phase_cls}">'
            f'<div class="timeline-dot"></div>'
            f'<div class="timeline-date">{esc(phase.date)}</div>'
            f'<div class="timeline-label">{esc(phase.label)}</div>'
            f"{detail_html}"
            f"</div>"
        )
    parts.append("</div>")

    parts.append("</div>")
    return "".join(parts)
