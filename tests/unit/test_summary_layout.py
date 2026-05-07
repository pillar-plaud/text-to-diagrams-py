"""顶层布局策略 + 完整文档结构断言。

测试目标:
- body grid 列数选择正确(1/2/3 块、wide / narrow 混合)
- wide block 跨整行(grid-column: 1 / -1)
- 完整文档结构:!DOCTYPE / charset / viewport / title / 移动端 media query
- 顺序:verdict 在 deferred 之前,deferred 在 actions 之前
"""

from __future__ import annotations

from text_to_diagrams.summary.models import (
    ActionItemsBlock,
    CausalChainBlock,
    ChainStep,
    ComparisonBlock,
    ComparisonOption,
    DeferredBlock,
    MetricItem,
    MetricsBlock,
    OwnerGroup,
    Phase,
    PipelineBlock,
    PipelineRoleNode,
    Role,
    SummarySpec,
    TimelineBlock,
    TodoItem,
    VerdictBlock,
)
from text_to_diagrams.summary.rendering.document import render_summary
from text_to_diagrams.summary.rendering.layout import grid_class


def _verdict() -> VerdictBlock:
    return VerdictBlock(tag="DECISION", title="选 A", tone="info")


def _causal() -> CausalChainBlock:
    return CausalChainBlock(
        steps=[
            ChainStep(text="原因"),
            ChainStep(text="结果", is_warning=True),
        ],
    )


def _comparison() -> ComparisonBlock:
    return ComparisonBlock(
        options=[
            ComparisonOption(id="a", name="方案 A"),
            ComparisonOption(id="b", name="方案 B"),
        ],
        winner_id="a",
    )


def _pipeline() -> PipelineBlock:
    return PipelineBlock(
        nodes=[
            PipelineRoleNode(role_id="r1", action="A"),
            PipelineRoleNode(role_id="r2", action="B"),
        ],
    )


def _timeline() -> TimelineBlock:
    return TimelineBlock(
        phases=[
            Phase(date="Q1", label="一"),
            Phase(date="Q2", label="二"),
        ],
    )


def _metrics() -> MetricsBlock:
    return MetricsBlock(
        items=[
            MetricItem(label="准确率", value="90%"),
            MetricItem(label="时延", value="320ms"),
        ],
    )


# ---------- grid_class ----------


def test_grid_class_no_blocks() -> None:
    assert grid_class([]) == "body-grid-single"


def test_grid_class_single_narrow_block() -> None:
    assert grid_class([_causal()]) == "body-grid-single"


def test_grid_class_two_narrow_blocks_uses_two_cols() -> None:
    assert grid_class([_causal(), _comparison()]) == "body-grid-two"


def test_grid_class_only_wide_blocks_uses_single_col() -> None:
    """只有 wide block(各自跨整行)时,grid 仍是单列即可。"""
    assert grid_class([_pipeline(), _timeline()]) == "body-grid-single"


def test_grid_class_wide_breaks_narrow_pairing() -> None:
    """narrow + wide + narrow:不存在连续 narrow,grid 单列。"""
    assert grid_class([_causal(), _pipeline(), _comparison()]) == "body-grid-single"


def test_grid_class_three_narrows_pairs() -> None:
    """3 个 narrow → 至少有连续两个 narrow,2 列网格。"""
    assert grid_class([_causal(), _comparison(), _metrics()]) == "body-grid-two"


# ---------- render_summary 文档结构 ----------


def _full_spec() -> SummarySpec:
    return SummarySpec(
        page_title="T",
        page_subtitle="副标题",
        verdict=_verdict(),
        body=[_causal(), _comparison(), _pipeline()],
        deferred=[DeferredBlock(title="X", body="后续讨论")],
        actions=ActionItemsBlock(
            groups=[OwnerGroup(owner_role_id="r1", items=[TodoItem(text="干活")])]
        ),
        roles=[
            Role(id="r1", name="一", color_id="cat-1"),
            Role(id="r2", name="二", color_id="cat-2"),
        ],
    )


def test_render_summary_has_full_html_document_structure() -> None:
    """standalone HTML 必须有完整文档骨架,稳定离开任何环境打开。"""
    html = render_summary(_full_spec())
    assert html.startswith("<!DOCTYPE html>")
    assert '<html lang="zh-CN">' in html
    assert '<meta charset="UTF-8">' in html
    assert '<meta name="viewport"' in html
    assert "<title>T</title>" in html
    assert "</body>\n</html>" in html or html.endswith("</html>")


def test_render_summary_includes_mobile_media_query() -> None:
    html = render_summary(_full_spec())
    assert "@media (max-width: 600px)" in html


def test_render_summary_attention_pyramid_order() -> None:
    """注意力金字塔:verdict → body → deferred → actions。"""
    html = render_summary(_full_spec())
    i_verdict = html.index('class="verdict ')
    i_body = html.index('class="body-grid')
    i_deferred = html.index('class="deferred"')
    i_actions = html.index('class="actions"')
    assert i_verdict < i_body < i_deferred < i_actions


def test_render_summary_no_external_css_var_dependency() -> None:
    """所有 CSS 变量必须在文档自己的 :root 里声明,不依赖宿主环境。"""
    html = render_summary(_full_spec())
    # var(--xxx) 引用一定要有对应的 --xxx: 声明
    import re
    used = set(re.findall(r"var\(--([a-z0-9-]+)\)", html))
    declared = set(re.findall(r"--([a-z0-9-]+):", html))
    missing = used - declared
    assert not missing, f"以下 CSS 变量被引用但未声明: {sorted(missing)}"


def test_render_summary_wide_blocks_marked_for_full_row() -> None:
    """body 里的 pipeline 必须打上 wide-block class,在 grid 里跨整行。"""
    html = render_summary(_full_spec())
    assert "wide-block" in html
    # CSS 规则也要对应
    assert ".body-grid .wide-block { grid-column: 1 / -1; }" in html


def test_render_summary_no_emojis_in_chrome() -> None:
    """设计指南反模式:不用 emoji 装饰。

    我们容许用户 bullet 里出现 ✓/✗(它们是符号不是 emoji);
    但模板里不应硬编码任何 emoji。这里只断言 chrome 部分干净,不验证用户内容。
    """
    html = render_summary(_full_spec())
    # 简单白名单检查:把用户文本(那些 inner text)排除,只检测 CSS 与 class
    css_chunk = html.split("</style>")[0]
    bad_emojis = ["🎉", "✨", "🚀", "🔥", "⚠️"]
    for e in bad_emojis:
        assert e not in css_chunk, f"CSS / chrome 不应含 emoji: {e}"
