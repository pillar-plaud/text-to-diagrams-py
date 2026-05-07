"""总结图(Summary Infographic)子包。

与 17 种图模式并列、可插拔的第二种产物形态:整篇文本一张 standalone HTML 图,
结论先行,代替阅读散文。详见 README "总结图(Summary Infographic)" 段落。
"""

from text_to_diagrams.summary.api import (
    generate_summary,
    generate_summary_sync,
)
from text_to_diagrams.summary.models import (
    ActionItemsBlock,
    BodyBlock,
    CausalChainBlock,
    ChainStep,
    ComparisonBlock,
    DeferredBlock,
    MetricItem,
    MetricsBlock,
    OwnerGroup,
    Phase,
    PipelineBlock,
    PipelineRoleNode,
    Role,
    RoleColorId,
    SummaryConfig,
    SummaryResult,
    SummarySpec,
    TimelineBlock,
    TodoItem,
    Tone,
    VerdictBlock,
)

__all__ = [
    "ActionItemsBlock",
    "BodyBlock",
    "CausalChainBlock",
    "ChainStep",
    "ComparisonBlock",
    "DeferredBlock",
    "MetricItem",
    "MetricsBlock",
    "OwnerGroup",
    "Phase",
    "PipelineBlock",
    "PipelineRoleNode",
    "Role",
    "RoleColorId",
    "SummaryConfig",
    "SummaryResult",
    "SummarySpec",
    "TimelineBlock",
    "TodoItem",
    "Tone",
    "VerdictBlock",
    "generate_summary",
    "generate_summary_sync",
]
