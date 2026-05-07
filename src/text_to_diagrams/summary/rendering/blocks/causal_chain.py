"""Causal chain block:垂直链式卡片 + 向下箭头。末端节点用 warning 色。"""

from __future__ import annotations

from text_to_diagrams.summary.models import CausalChainBlock
from text_to_diagrams.summary.rendering._html import cls, esc


def render_causal_chain(block: CausalChainBlock) -> str:
    parts: list[str] = []

    parts.append('<div class="panel narrow-block">')

    if block.label:
        parts.append(f'<div class="panel-label">{esc(block.label)}</div>')
    if block.title:
        parts.append(f'<div class="panel-title">{esc(block.title)}</div>')

    parts.append('<div class="chain">')
    last_idx = len(block.steps) - 1
    for i, step in enumerate(block.steps):
        item_cls = cls("chain-item", "chain-item-warn" if step.is_warning else None)
        num = ["①", "②", "③", "④", "⑤", "⑥"][i] if i < 6 else f"{i+1}"
        parts.append(
            f'<div class="{item_cls}">'
            f'<span class="chain-num">{num}</span>'
            f"<span>{esc(step.text)}</span>"
            f"</div>"
        )
        if i < last_idx:
            parts.append('<div class="chain-arrow">↓</div>')
    parts.append("</div>")

    if block.foot:
        # 兼容多行:把换行转 <br>
        foot_html = esc(block.foot).replace("\n", "<br>")
        parts.append(f'<div class="panel-foot">{foot_html}</div>')

    parts.append("</div>")
    return "".join(parts)
