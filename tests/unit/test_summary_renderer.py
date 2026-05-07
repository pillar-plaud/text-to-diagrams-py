"""8 个 block 各自的 HTML 片段断言。

snapshot 思路:不比对完整字符串(脆),只断言关键 class / 文本 / 设计意图(WIN 徽章 /
DEFERRED 徽章 / 阻塞点徽章 / 末端 warning / owner 分组)是否出现。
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
    TimelineBlock,
    TodoItem,
    VerdictBlock,
)
from text_to_diagrams.summary.rendering.blocks.action_items import render_action_items
from text_to_diagrams.summary.rendering.blocks.causal_chain import render_causal_chain
from text_to_diagrams.summary.rendering.blocks.comparison import render_comparison
from text_to_diagrams.summary.rendering.blocks.deferred import render_deferred
from text_to_diagrams.summary.rendering.blocks.metrics import render_metrics
from text_to_diagrams.summary.rendering.blocks.pipeline import render_pipeline
from text_to_diagrams.summary.rendering.blocks.timeline import render_timeline
from text_to_diagrams.summary.rendering.blocks.verdict import render_verdict


def test_verdict_renders_tone_class_and_badge() -> None:
    block = VerdictBlock(tag="DECISION", title="结论", subtitle="副标题", tone="warning")
    html = render_verdict(block)
    assert "verdict-warning" in html
    assert "verdict-badge-warning" in html
    assert ">DECISION<" in html
    assert ">结论<" in html
    assert ">副标题<" in html


def test_verdict_escapes_html_in_user_text() -> None:
    """用户文本里的 < / & 必须被转义,防 XSS。"""
    block = VerdictBlock(
        tag="<script>",
        title="<img onerror='x'>",
        tone="info",
    )
    html = render_verdict(block)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<img" not in html
    assert "&lt;img" in html


def test_causal_chain_marks_warning_step() -> None:
    block = CausalChainBlock(
        title="问题链",
        steps=[
            ChainStep(text="原因 1"),
            ChainStep(text="原因 2"),
            ChainStep(text="后果", is_warning=True),
        ],
        foot="本质是策略问题",
    )
    html = render_causal_chain(block)
    assert "chain-item-warn" in html
    # 末端节点的文本必须出现
    assert "后果" in html
    # foot 也要出现
    assert "本质是策略问题" in html
    # 2 个箭头(3 步之间 2 个)
    assert html.count("chain-arrow") == 2


def test_comparison_marks_winner_and_dims_losers() -> None:
    block = ComparisonBlock(
        options=[
            ComparisonOption(id="a", name="方案 A", bullets=["✓ 已存在"]),
            ComparisonOption(id="b", name="方案 B", bullets=["✓ 视觉好"]),
        ],
        winner_id="b",
        note="差异在 X",
    )
    html = render_comparison(block)
    assert ">WIN<" in html
    # 落选项 dim 类
    assert "option-dim" in html
    assert "option-win" in html
    # 赢家名字应该是 win-color
    assert "option-name-win" in html
    assert "option-name-dim" in html
    # note 渲染到 info-note
    assert "info-note" in html
    assert "差异在 X" in html


def test_pipeline_renders_role_and_bottleneck_badge() -> None:
    block = PipelineBlock(
        title="执行链",
        nodes=[
            PipelineRoleNode(role_id="r1", action="动作 1"),
            PipelineRoleNode(role_id="r2", action="动作 2", note="备注"),
        ],
        bottleneck_role_id="r2",
    )
    roles = {
        "r1": Role(id="r1", name="角色一", color_id="cat-1"),
        "r2": Role(id="r2", name="角色二", color_id="cat-3"),
    }
    html = render_pipeline(block, roles)
    assert "角色一" in html
    assert "角色二" in html
    assert "动作 1" in html
    assert "block-badge" in html
    assert "阻塞点" in html
    # cat-1 紫 hex / cat-3 珊瑚 hex 应被 inline 写入
    assert "#7f77dd" in html  # cat-1 border
    assert "#d85a30" in html  # cat-3 border


def test_pipeline_no_bottleneck_no_badge() -> None:
    block = PipelineBlock(
        nodes=[
            PipelineRoleNode(role_id="r1", action="A"),
            PipelineRoleNode(role_id="r2", action="B"),
        ],
    )
    roles = {
        "r1": Role(id="r1", name="一", color_id="cat-1"),
        "r2": Role(id="r2", name="二", color_id="cat-2"),
    }
    html = render_pipeline(block, roles)
    assert "block-badge" not in html
    assert "阻塞点" not in html


def test_timeline_renders_phases_and_focal() -> None:
    block = TimelineBlock(
        phases=[
            Phase(date="Q1", label="启动", detail="细节 A"),
            Phase(date="Q2", label="冲刺", is_focal=True),
            Phase(date="Q3", label="复盘"),
        ],
    )
    html = render_timeline(block)
    assert "Q1" in html and "Q2" in html and "Q3" in html
    assert "timeline-phase-focal" in html
    assert "细节 A" in html


def test_metrics_renders_status_classes() -> None:
    block = MetricsBlock(
        items=[
            MetricItem(label="准确率", value="92%", status="positive"),
            MetricItem(label="时延", value="320ms", sublabel="p95", status="warning"),
            MetricItem(label="成本", value="$0.012", status="neutral"),
        ],
    )
    html = render_metrics(block)
    assert "metric-value-positive" in html
    assert "metric-value-warning" in html
    assert "metric-value-neutral" in html
    assert "p95" in html


def test_deferred_has_dashed_label_and_tag() -> None:
    block = DeferredBlock(title="某事项", body="后续讨论,不阻塞当前")
    html = render_deferred(block)
    assert "deferred-tag" in html
    assert ">DEFERRED<" in html
    assert "某事项" in html
    assert "后续讨论" in html


def test_action_items_grouped_by_owner_with_color_border() -> None:
    block = ActionItemsBlock(
        groups=[
            OwnerGroup(owner_role_id="alice", items=[TodoItem(text="任务 A")]),
            OwnerGroup(
                owner_role_id="bob",
                items=[
                    TodoItem(text="任务 B1", deadline="周五"),
                    TodoItem(text="任务 B2"),
                ],
            ),
        ],
    )
    roles = {
        "alice": Role(id="alice", name="Alice", color_id="cat-1"),
        "bob": Role(id="bob", name="Bob", color_id="cat-3"),
    }
    html = render_action_items(block, roles)
    # 每个 owner 一个 owner-block,顶部有彩色 border
    assert html.count('class="owner-block"') == 2
    assert "@Alice" in html
    assert "@Bob" in html
    # cat-1 / cat-3 border hex 应在 inline style 里
    assert "border-top:2px solid #7f77dd" in html
    assert "border-top:2px solid #d85a30" in html
    # 截止日期渲染
    assert "周五" in html
    # 每个 todo 前的 ☐
    assert html.count("☐") == 3
