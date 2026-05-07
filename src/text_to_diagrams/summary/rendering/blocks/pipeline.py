"""Pipeline block:横向角色接力。瓶颈节点贴"阻塞点"徽章。

每个 role 一个 cat-N 配色,通过 inline style 绑定具体 hex(避免动态 class 名爆炸)。
"""

from __future__ import annotations

from text_to_diagrams.summary.models import PipelineBlock, Role
from text_to_diagrams.summary.rendering._html import esc
from text_to_diagrams.summary.tokens import category_color


def render_pipeline(block: PipelineBlock, roles: dict[str, Role]) -> str:
    parts: list[str] = []

    parts.append('<div class="panel wide-block">')

    if block.label:
        parts.append(f'<div class="panel-label">{esc(block.label)}</div>')
    if block.title:
        parts.append(f'<div class="panel-title">{esc(block.title)}</div>')

    last = len(block.nodes) - 1
    parts.append('<div class="pipeline">')
    for i, node in enumerate(block.nodes):
        role = roles.get(node.role_id)
        role_name = role.name if role else node.role_id
        cat = role.color_id if role else "cat-1"

        bg = category_color(cat, "bg")
        border = category_color(cat, "border")
        text = category_color(cat, "text")
        text_dark = category_color(cat, "text-dark")

        is_block = node.role_id == block.bottleneck_role_id
        block_badge = (
            '<span class="block-badge">阻塞点</span>' if is_block else ""
        )
        note_html = ""
        if node.note:
            note_html = (
                f'<div class="role-note" style="color:{text};">'
                f"{esc(node.note)}</div>"
            )

        parts.append(
            f'<div class="role-card" style="background:{bg};border-left:3px solid {border};">'
            f"{block_badge}"
            f'<div class="role-name" style="color:{text};">{esc(role_name)}</div>'
            f'<div class="role-action" style="color:{text_dark};">{esc(node.action)}</div>'
            f"{note_html}"
            f"</div>"
        )
        if i < last:
            parts.append('<div class="pipeline-arrow">→</div>')
    parts.append("</div>")

    parts.append("</div>")
    return "".join(parts)
