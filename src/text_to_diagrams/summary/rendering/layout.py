"""body 区的自动布局策略。

设计指南 §2 的"注意力优先级金字塔"映射到 CSS grid:
- narrow block(causal_chain / comparison / metrics):允许两两并排
- wide block(pipeline / timeline):始终跨整行(grid-column: 1 / -1)

具体规则:
- 0 块 → 不渲染 body 区
- 1 块 → 单列(自动占满)
- 2 块都是 narrow → 并排(2 列)
- 2 块至少一个 wide → 各自跨整行
- 3+ 块 → 2 列网格,wide block 跨整行,narrow block 按顺序填格
"""

from __future__ import annotations

from text_to_diagrams.summary.models import (
    BodyBlock,
    CausalChainBlock,
    ComparisonBlock,
    MetricsBlock,
    PipelineBlock,
    TimelineBlock,
)

WIDE_BLOCK_TYPES = (PipelineBlock, TimelineBlock)
NARROW_BLOCK_TYPES = (CausalChainBlock, ComparisonBlock, MetricsBlock)


def is_wide(block: BodyBlock) -> bool:
    """pipeline / timeline 是宽块,需要跨整行。"""
    return isinstance(block, WIDE_BLOCK_TYPES)


def is_narrow(block: BodyBlock) -> bool:
    return isinstance(block, NARROW_BLOCK_TYPES)


def grid_class(blocks: list[BodyBlock]) -> str:
    """根据 body 区组成挑 grid 类。

    返回值是要套在 .body-grid 外层的额外 class:
    - "body-grid-single": 1 列(用于只有 1 块或全部都是 wide 的情况)
    - "body-grid-two": 2 列(用于至少 2 个连续 narrow 块)
    """
    if not blocks:
        return "body-grid-single"

    has_narrow_pair = False
    prev_narrow = False
    for b in blocks:
        narrow = is_narrow(b)
        if narrow and prev_narrow:
            has_narrow_pair = True
            break
        prev_narrow = narrow

    return "body-grid-two" if has_narrow_pair else "body-grid-single"
