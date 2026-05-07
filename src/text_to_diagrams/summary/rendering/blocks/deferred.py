"""Deferred block:虚线边 + DEFERRED 徽章 + opacity 0.85,视觉权重明确低于主线。"""

from __future__ import annotations

from text_to_diagrams.summary.models import DeferredBlock
from text_to_diagrams.summary.rendering._html import esc


def render_deferred(block: DeferredBlock) -> str:
    return (
        '<div class="deferred">'
        '<div class="deferred-head">'
        '<span class="deferred-tag">DEFERRED</span>'
        f'<span class="deferred-title">{esc(block.title)}</span>'
        "</div>"
        f'<div class="deferred-body">{esc(block.body)}</div>'
        "</div>"
    )
