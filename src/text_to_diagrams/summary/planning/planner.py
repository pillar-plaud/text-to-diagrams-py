"""Summary planner:1 次 LLM 调用,抽取 SummarySpec。

校验失败时给 LLM 一次反馈重试机会;再失败抛 SummaryPlanningError。
"""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.models import TokenUsage
from text_to_diagrams.summary.exceptions import SummaryPlanningError
from text_to_diagrams.summary.models import SummarySpec
from text_to_diagrams.summary.planning.prompts import (
    build_planner_system,
    build_planner_user,
)

logger = logging.getLogger(__name__)


async def plan_summary(
    *,
    client: LLMClient,
    model: str,
    source_text: str,
) -> tuple[SummarySpec, TokenUsage]:
    """主入口。返回抽取出的 SummarySpec 和该次调用的 token 用量。

    LLMClient.structured 已经做了一层 Pydantic 校验,这里捕获 RuntimeError(包含
    Pydantic ValidationError 的 wrapper)做反馈重试。
    """

    system = build_planner_system()
    user = build_planner_user(source_text)

    try:
        spec, usage = await client.structured(
            model=model,
            system=system,
            user=user,
            schema_model=SummarySpec,
            temperature=0.3,
        )
        return spec, usage
    except RuntimeError as e:
        # client.structured 里把 ValidationError 包成了 RuntimeError(消息含字段路径)
        msg = str(e)
        logger.warning("summary planner first attempt failed: %s", msg[:500])

    # 反馈重试:把第一次的错误信息塞进 user prompt
    feedback = (
        "你上次返回的 JSON 校验失败,错误如下。请仔细修复后重新生成,**只返回 JSON 不要解释**:\n\n"
        + msg
    )
    retry_user = user + "\n\n# 上次的错误反馈\n\n" + feedback

    try:
        spec, usage = await client.structured(
            model=model,
            system=system,
            user=retry_user,
            schema_model=SummarySpec,
            temperature=0.2,
        )
        return spec, usage
    except (RuntimeError, ValidationError, json.JSONDecodeError) as e:
        raise SummaryPlanningError(
            f"Summary planner 重试后仍失败:{e}"
        ) from e
