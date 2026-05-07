"""Verdict block:页首横条,状态色背景。"""

from __future__ import annotations

from text_to_diagrams.summary.models import VerdictBlock
from text_to_diagrams.summary.rendering._html import esc


def render_verdict(block: VerdictBlock) -> str:
    """返回 .verdict 横条 HTML。tone 决定背景色 / 徽章色。"""
    tone = block.tone  # info | positive | warning | danger
    sub_html = ""
    if block.subtitle:
        sub_html = f'<div class="verdict-sub">{esc(block.subtitle)}</div>'

    return (
        f'<div class="verdict verdict-{tone}">'
        f'<div class="verdict-badge verdict-badge-{tone}">{esc(block.tag)}</div>'
        f'<div class="verdict-body">'
        f'<div class="verdict-title">{esc(block.title)}</div>'
        f"{sub_html}"
        f"</div>"
        f"</div>"
    )
