"""总结图子包的异常类型。

挂在主库异常层级下,业务方可以用 `except TextToDiagramsError` 一并捕获。
"""

from __future__ import annotations

from text_to_diagrams.exceptions import PlanningError, RenderingError


class SummaryPlanningError(PlanningError):
    """总结图规划阶段失败。

    典型场景:
    - LLM 返回的 SummarySpec 不通过 Pydantic 校验(如 winner_id 不命中、role_id 引用未声明)
    - roles 总数超过 4 且重试后仍未收敛
    """


class SummaryRenderingError(RenderingError):
    """总结图渲染阶段失败。理论上不会发生(纯 Python 模板),发生即 bug。"""
