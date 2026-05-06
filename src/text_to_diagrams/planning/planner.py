"""Planner:LLM 调用 + 锚点 ID 校验。

失败时(LLM 引用了不存在的锚点 ID)用反馈再调一次。两次都失败抛 PlanningError。
"""

from __future__ import annotations

import logging

from text_to_diagrams.exceptions import PlanningError
from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.markdown.outline import MdOutline
from text_to_diagrams.models import AnchorKind, Plan, TokenUsage
from text_to_diagrams.planning.prompts import build_planner_system, build_planner_user
from text_to_diagrams.style.tokens import Style

logger = logging.getLogger(__name__)


def _validate_plan_anchors(plan: Plan, outline: MdOutline) -> list[str]:
    """检查每个 diagram 的 anchor 引用的 ID 都存在。返回错误信息列表。"""
    section_ids = {h.id for h in outline.headings}
    paragraph_ids = {p.id for p in outline.paragraphs}
    errors: list[str] = []

    for i, d in enumerate(plan.diagrams, 1):
        a = d.anchor
        if a.kind in (AnchorKind.end_of_section, AnchorKind.after_heading):
            if a.section_id not in section_ids:
                errors.append(
                    f"diagram {i} ({d.type.value}): anchor.section_id={a.section_id!r} "
                    f"不在文档 outline 里。可选 section_id: {sorted(section_ids)}"
                )
        elif a.kind == AnchorKind.after_paragraph:
            if a.paragraph_id not in paragraph_ids:
                errors.append(
                    f"diagram {i} ({d.type.value}): anchor.paragraph_id={a.paragraph_id!r} "
                    f"不在文档 outline 里。可选 paragraph_id: {sorted(paragraph_ids)}"
                )
    return errors


async def plan_diagrams(
    *,
    client: LLMClient,
    model: str,
    source_text: str,
    outline: MdOutline,
    style: Style,
) -> tuple[Plan, TokenUsage]:
    """主入口:返回 Plan 和该次调用的 token 用量。"""

    system = build_planner_system()
    user = build_planner_user(source_text, outline, style)

    plan, usage = await client.structured(
        model=model,
        system=system,
        user=user,
        schema_model=Plan,
        temperature=0.3,
    )

    errors = _validate_plan_anchors(plan, outline)
    if errors:
        # 给 LLM 一个机会自我纠正
        logger.warning("planner anchor validation failed, retrying once: %s", errors)
        feedback = (
            "你上次返回的 Plan 里以下 anchor 引用了不存在的 ID。请重新生成,"
            "锚点必须从「锚点候选」中实际存在的 ID 里选:\n\n"
            + "\n".join(f"- {e}" for e in errors)
        )
        retry_user = user + "\n\n# 上次的错误反馈\n\n" + feedback
        plan2, usage2 = await client.structured(
            model=model,
            system=system,
            user=retry_user,
            schema_model=Plan,
            temperature=0.2,
        )
        usage.add(usage2)
        errors2 = _validate_plan_anchors(plan2, outline)
        if errors2:
            raise PlanningError(
                "Planner 重试后仍返回了不存在的锚点:\n" + "\n".join(errors2)
            )
        plan = plan2

    return plan, usage
