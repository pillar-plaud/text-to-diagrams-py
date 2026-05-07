"""Action items block:**强制按 owner 分组**。每组顶部 border-top: 2px solid {owner-color}。

设计指南反模式 §1:按时间排序的 todo list 让每个人都要扫全表才能找到自己的任务。
按 owner 分组,每个人扫自己的色块就够了。
"""

from __future__ import annotations

from text_to_diagrams.summary.models import ActionItemsBlock, Role
from text_to_diagrams.summary.rendering._html import esc
from text_to_diagrams.summary.tokens import category_color


def render_action_items(block: ActionItemsBlock, roles: dict[str, Role]) -> str:
    parts: list[str] = []

    parts.append('<div class="actions">')

    label = block.label or "行动项 · 按 owner 分组"
    parts.append(f'<div class="panel-label" style="margin-bottom: 12px;">{esc(label)}</div>')

    parts.append('<div class="actions-grid">')
    for group in block.groups:
        role = roles.get(group.owner_role_id)
        role_name = role.name if role else group.owner_role_id
        cat = role.color_id if role else "cat-1"
        border = category_color(cat, "border")
        text = category_color(cat, "text")

        parts.append(
            f'<div class="owner-block" style="border-top:2px solid {border};">'
            f'<div class="owner-name" style="color:{text};">@{esc(role_name)}</div>'
            '<div class="todo-list">'
        )
        for item in group.items:
            deadline = ""
            if item.deadline:
                deadline = f' <span class="todo-deadline">({esc(item.deadline)})</span>'
            parts.append(
                '<div class="todo-item">'
                '<span class="todo-box">☐</span>'
                f"<span>{esc(item.text)}{deadline}</span>"
                "</div>"
            )
        parts.append("</div></div>")
    parts.append("</div>")
    parts.append("</div>")
    return "".join(parts)
