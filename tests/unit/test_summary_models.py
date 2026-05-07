"""SummarySpec 模型校验。

只测 Pydantic 校验逻辑,不调 LLM、不渲染。
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from text_to_diagrams.summary.models import (
    ActionItemsBlock,
    CausalChainBlock,
    ChainStep,
    ComparisonBlock,
    ComparisonOption,
    OwnerGroup,
    PipelineBlock,
    PipelineRoleNode,
    Role,
    SummarySpec,
    TodoItem,
    VerdictBlock,
)


def _verdict() -> VerdictBlock:
    return VerdictBlock(tag="DECISION", title="先换更好的,再迭代更合适的", tone="info")


def test_minimal_spec_with_only_verdict_is_valid() -> None:
    """最小可用 spec:仅 verdict + page_title。body / actions / roles 允许全空。"""
    spec = SummarySpec(page_title="测试", verdict=_verdict())
    assert spec.body == []
    assert spec.actions is None
    assert spec.roles == []


def test_verdict_can_be_null_for_skip_path() -> None:
    """无 verdict 时返回 None,管线层据此降级跳过总结图。"""
    spec = SummarySpec(page_title="无结论的纯叙事文本", verdict=None)
    assert spec.verdict is None


def test_comparison_winner_must_be_valid_id() -> None:
    """winner_id 必须命中 options[].id。"""
    options = [
        ComparisonOption(id="a", name="方案 A"),
        ComparisonOption(id="b", name="方案 B"),
    ]

    # 合法:winner_id='b'
    block = ComparisonBlock(options=options, winner_id="b")
    assert block.winner_id == "b"

    # 非法:winner_id='c' 不在 ids 中
    with pytest.raises(ValidationError, match="winner_id"):
        ComparisonBlock(options=options, winner_id="c")


def test_comparison_option_ids_must_be_unique() -> None:
    """options[].id 必须唯一,否则可能渲染出多个赢家。"""
    options = [
        ComparisonOption(id="a", name="方案 A"),
        ComparisonOption(id="a", name="方案 A 变体"),
    ]

    with pytest.raises(ValidationError, match="重复"):
        ComparisonBlock(options=options, winner_id="a")


def test_roles_count_capped_at_4() -> None:
    """角色总数 ≤ 4。超过由 Pydantic 拒绝。"""
    too_many = [
        Role(id=f"r{i}", name=f"角色{i}", color_id="cat-1") for i in range(5)
    ]
    with pytest.raises(ValidationError):
        SummarySpec(page_title="t", verdict=_verdict(), roles=too_many)


def test_role_ids_must_be_unique() -> None:
    """roles[].id 必须唯一,否则 renderer 的 role_map 会静默覆盖。"""
    roles = [
        Role(id="owner", name="Owner A", color_id="cat-1"),
        Role(id="owner", name="Owner B", color_id="cat-2"),
    ]

    with pytest.raises(ValidationError, match="重复"):
        SummarySpec(page_title="t", verdict=_verdict(), roles=roles)


def test_pipeline_role_id_must_be_declared() -> None:
    """pipeline.nodes[].role_id 必须命中 spec.roles[].id。"""
    pipe = PipelineBlock(
        nodes=[
            PipelineRoleNode(role_id="alpha", action="A"),
            PipelineRoleNode(role_id="beta", action="B"),
        ],
    )

    # 合法:roles 声明了 alpha/beta
    spec_ok = SummarySpec(
        page_title="t",
        verdict=_verdict(),
        body=[pipe],
        roles=[
            Role(id="alpha", name="A", color_id="cat-1"),
            Role(id="beta", name="B", color_id="cat-2"),
        ],
    )
    assert spec_ok.body == [pipe]

    # 非法:roles 只声明了 alpha,beta 未声明
    with pytest.raises(ValidationError, match="beta"):
        SummarySpec(
            page_title="t",
            verdict=_verdict(),
            body=[pipe],
            roles=[Role(id="alpha", name="A", color_id="cat-1")],
        )


def test_pipeline_bottleneck_role_id_must_be_declared() -> None:
    pipe = PipelineBlock(
        nodes=[
            PipelineRoleNode(role_id="alpha", action="A"),
            PipelineRoleNode(role_id="beta", action="B"),
        ],
        bottleneck_role_id="ghost",
    )
    with pytest.raises(ValidationError, match="ghost"):
        SummarySpec(
            page_title="t",
            verdict=_verdict(),
            body=[pipe],
            roles=[
                Role(id="alpha", name="A", color_id="cat-1"),
                Role(id="beta", name="B", color_id="cat-2"),
            ],
        )


def test_actions_owner_role_id_must_be_declared() -> None:
    """actions.groups[].owner_role_id 必须命中 spec.roles[].id。"""
    actions = ActionItemsBlock(
        groups=[
            OwnerGroup(owner_role_id="ghost", items=[TodoItem(text="干活")]),
        ],
    )
    with pytest.raises(ValidationError, match="ghost"):
        SummarySpec(page_title="t", verdict=_verdict(), actions=actions, roles=[])


def test_action_items_must_have_groups_not_flat_list() -> None:
    """ActionItemsBlock 强制按 owner 分组,groups ≥ 1 且每组 items ≥ 1。"""
    with pytest.raises(ValidationError):
        ActionItemsBlock(groups=[])  # 空 groups

    with pytest.raises(ValidationError):
        ActionItemsBlock(
            groups=[OwnerGroup(owner_role_id="a", items=[])]
        )


def test_causal_chain_min_steps() -> None:
    """因果链至少 2 步,否则不算因果。"""
    with pytest.raises(ValidationError):
        CausalChainBlock(steps=[ChainStep(text="单步")])

    block = CausalChainBlock(
        steps=[ChainStep(text="原因"), ChainStep(text="结果", is_warning=True)]
    )
    assert len(block.steps) == 2
