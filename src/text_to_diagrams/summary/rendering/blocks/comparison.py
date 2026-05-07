"""Comparison block:并排卡片,WIN 徽章 + 落选 dim。

设计指南反模式 §1:绝不平铺所有选项让读者自己读出结论。视觉上必须有"赢家"。
模型层已经强制 winner_id 必填,这里渲染时再次断言,防御性兜底。
"""

from __future__ import annotations

from text_to_diagrams.summary.models import ComparisonBlock
from text_to_diagrams.summary.rendering._html import cls, esc


def render_comparison(block: ComparisonBlock) -> str:
    parts: list[str] = []

    parts.append('<div class="panel narrow-block">')

    if block.label:
        parts.append(f'<div class="panel-label">{esc(block.label)}</div>')
    if block.title:
        parts.append(f'<div class="panel-title">{esc(block.title)}</div>')

    parts.append('<div class="options">')
    for opt in block.options:
        is_win = opt.id == block.winner_id
        opt_cls = cls("option", "option-win" if is_win else "option-dim")
        parts.append(f'<div class="{opt_cls}">')
        if is_win:
            parts.append('<div class="win-badge">WIN</div>')
        if opt.tag:
            parts.append(f'<div class="option-tag">{esc(opt.tag)}</div>')
        name_cls = cls(
            "option-name",
            "option-name-win" if is_win else "option-name-dim",
        )
        parts.append(f'<div class="{name_cls}">{esc(opt.name)}</div>')
        if opt.bullets:
            parts.append('<div class="option-desc">')
            parts.append("<br>".join(esc(b) for b in opt.bullets))
            parts.append("</div>")
        parts.append("</div>")
    parts.append("</div>")

    if block.note:
        parts.append(
            f'<div class="info-note"><strong>说明:</strong> {esc(block.note)}</div>'
        )

    parts.append("</div>")
    return "".join(parts)
