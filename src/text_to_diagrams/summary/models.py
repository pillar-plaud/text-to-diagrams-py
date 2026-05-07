"""总结图的核心数据模型。

设计要点:
- `SummarySpec` 是 LLM 抽取的"原语集合 + 必要属性",不含视觉决策(颜色/位置/尺寸由 renderer 决定)。
- 8 种 Block 用 `kind` 字段做判别(discriminator),OpenAI structured output + Pydantic v2 都能稳。
- 颜色按 `color_id`(枚举:cat-1 / cat-2 / cat-3 / cat-4)引用,renderer 端再映射到具体 hex,
  避免 LLM 直接吐 hex 导致漂色。
- `roles` 总数 ≤ 4(设计指南反模式 §5);超过由 planner 层校验拒绝。
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from text_to_diagrams.models import TokenUsage

# ---------- 枚举 ----------

Tone = Literal["info", "positive", "warning", "danger"]
"""verdict 的状态色,4 档语义色之一。"""

MetricStatus = Literal["positive", "warning", "danger", "neutral"]
"""维度评估卡片的健康度色阶。"""

RoleColorId = Literal["cat-1", "cat-2", "cat-3", "cat-4"]
"""角色分类色。最多 4 种,renderer 映射到具体 hex。"""


# ---------- 角色 ----------


class Role(BaseModel):
    """出现在 pipeline / actions 中的人或系统。color_id 由 planner 自由分配,
    保证同一个角色在 legend / pipeline / actions 里颜色一致。"""

    id: str = Field(description="角色稳定 id,在 pipeline/actions 里被 owner_id 引用")
    name: str = Field(description="显示名,如 'Pillar Liang' / '上进'")
    color_id: RoleColorId


# ---------- Verdict ----------


class VerdictBlock(BaseModel):
    """页首横条。读者第一眼看到的"结论先行"。"""

    kind: Literal["verdict"] = "verdict"
    tag: str = Field(description="短标签,大写,如 DECISION / RESULT / VERDICT / DIAGNOSIS")
    title: str = Field(description="一句话核心结论,显示为大字号")
    subtitle: str | None = Field(default=None, description="补充说明,小字号显示在 title 下")
    tone: Tone = Field(default="info", description="info=蓝(决策)、positive=绿(通过)、warning=琥珀(保留)、danger=红(否定)")


# ---------- Causal chain ----------


class ChainStep(BaseModel):
    text: str = Field(description="一步的内容,12-30 个汉字最佳")
    is_warning: bool = Field(default=False, description="末端节点(后果/风险)用 warning 色")


class CausalChainBlock(BaseModel):
    """因果链:A → B → C,末端节点警示色。"""

    kind: Literal["causal_chain"] = "causal_chain"
    label: str | None = Field(default=None, description="小标签,如 '诊断 · 文字密度失控',大写化显示")
    title: str | None = Field(default=None, description="块标题")
    steps: list[ChainStep] = Field(min_length=2, max_length=6)
    foot: str | None = Field(default=None, description="脚注,如 '本质是 prompt/抽取策略问题,不是单纯视觉问题'")


# ---------- Comparison ----------


class ComparisonOption(BaseModel):
    id: str = Field(description="稳定 id,winner_id 引用它")
    tag: str | None = Field(default=None, description="如 '方案 A' / '方案 B'")
    name: str = Field(description="选项名")
    bullets: list[str] = Field(default_factory=list, description="2-4 个要点,用 ✓/✗ 前缀表达正反")


class ComparisonBlock(BaseModel):
    """方案对比 / 取舍。**必须有赢家** —— winner_id 命中 options 之一。"""

    kind: Literal["comparison"] = "comparison"
    label: str | None = None
    title: str | None = None
    options: list[ComparisonOption] = Field(min_length=2, max_length=3)
    winner_id: str = Field(description="必填,必须等于 options[].id 之一")
    note: str | None = Field(default=None, description="对比结论的简短解释,如 '差异点主要在 X,适配成本不高'")

    @model_validator(mode="after")
    def _check_winner(self) -> ComparisonBlock:
        option_ids = [o.id for o in self.options]
        duplicate_ids = sorted({id_ for id_ in option_ids if option_ids.count(id_) > 1})
        if duplicate_ids:
            raise ValueError(f"ComparisonBlock.options[].id 存在重复: {duplicate_ids}")

        ids = set(option_ids)
        if self.winner_id not in ids:
            raise ValueError(
                f"ComparisonBlock.winner_id={self.winner_id!r} 不在 options ids {sorted(ids)} 中"
            )
        return self


# ---------- Pipeline ----------


class PipelineRoleNode(BaseModel):
    role_id: str = Field(description="引用 SummarySpec.roles[].id")
    action: str = Field(description="该角色的关键动作,如 '提供 skill 文件'")
    note: str | None = Field(default=None, description="简短说明,如 'text-to-chart 结构'")


class PipelineBlock(BaseModel):
    """横向 pipeline:多个角色接力完成一件事。bottleneck_role_id 高亮阻塞点。"""

    kind: Literal["pipeline"] = "pipeline"
    label: str | None = None
    title: str | None = None
    nodes: list[PipelineRoleNode] = Field(min_length=2, max_length=5)
    bottleneck_role_id: str | None = Field(
        default=None, description="哪个节点是阻塞点,贴'阻塞点'徽章;不填则无"
    )


# ---------- Timeline ----------


class Phase(BaseModel):
    date: str = Field(description="时间标签,如 '2024.3' / 'Week 1' / 'Q1'")
    label: str = Field(description="阶段名")
    detail: str | None = Field(default=None, description="一行关键事件")
    is_focal: bool = False


class TimelineBlock(BaseModel):
    """横向时间线 / 阶段。每个节点是一个快照。"""

    kind: Literal["timeline"] = "timeline"
    label: str | None = None
    title: str | None = None
    phases: list[Phase] = Field(min_length=2, max_length=8)


# ---------- Metrics ----------


class MetricItem(BaseModel):
    label: str = Field(description="维度名,如 '准确率' / '成本' / '响应时延'")
    value: str = Field(description="主数值(显示为大字号),如 '85%' / '$0.012' / '320ms'")
    sublabel: str | None = Field(default=None, description="副标签,如 '环比 +2%' / 'p95'")
    status: MetricStatus = Field(default="neutral")


class MetricsBlock(BaseModel):
    """维度评估 / 分类清单。auto-fit grid。"""

    kind: Literal["metrics"] = "metrics"
    label: str | None = None
    title: str | None = None
    items: list[MetricItem] = Field(min_length=2, max_length=8)


# ---------- Deferred ----------


class DeferredBlock(BaseModel):
    """暂缓 / 次要事项。虚线边 + DEFERRED 徽章 + opacity 0.85。"""

    kind: Literal["deferred"] = "deferred"
    title: str = Field(description="暂缓事项的标题")
    body: str = Field(description="一两句说明 + 为什么暂缓")


# ---------- Action items ----------


class TodoItem(BaseModel):
    text: str = Field(description="任务描述")
    deadline: str | None = Field(default=None, description="截止时间,可选")


class OwnerGroup(BaseModel):
    """一个 owner 的任务组。"""

    owner_role_id: str = Field(description="引用 SummarySpec.roles[].id")
    items: list[TodoItem] = Field(min_length=1, max_length=6)


class ActionItemsBlock(BaseModel):
    """行动项 —— **强制按 owner 分组**,不接受扁平列表。"""

    kind: Literal["action_items"] = "action_items"
    label: str | None = Field(default=None, description="如 '行动项 · 按 owner 分组'")
    groups: list[OwnerGroup] = Field(min_length=1, max_length=4)


# ---------- Body 判别联合 ----------

BodyBlock = Annotated[
    CausalChainBlock | ComparisonBlock | PipelineBlock | TimelineBlock | MetricsBlock,
    Field(discriminator="kind"),
]
"""body 区允许的 5 种原语。verdict / deferred / action_items 各自是单独字段,不进 body。"""


# ---------- 顶层 Spec ----------


class SummarySpec(BaseModel):
    """LLM 抽取出的原语集合。renderer 不需要任何额外信息就能出图。"""

    page_title: str
    page_subtitle: str | None = None
    verdict: VerdictBlock | None = Field(
        default=None,
        description="必须从文本里提炼出一句结论;如果文本不含明确结论(纯叙事/纯参考资料),返回 null,管线层会跳过总结图",
    )
    body: list[BodyBlock] = Field(default_factory=list, max_length=6)
    deferred: list[DeferredBlock] = Field(default_factory=list, max_length=3)
    actions: ActionItemsBlock | None = None
    roles: list[Role] = Field(
        default_factory=list,
        max_length=4,
        description="出现在 pipeline / actions 里的所有角色;总数 ≤ 4(超过将报错)",
    )

    @model_validator(mode="after")
    def _check_role_refs(self) -> SummarySpec:
        """所有引用 role_id 的位置都必须命中 roles[].id。"""
        role_id_values = [r.id for r in self.roles]
        duplicate_role_ids = sorted(
            {id_ for id_ in role_id_values if role_id_values.count(id_) > 1}
        )
        if duplicate_role_ids:
            raise ValueError(f"roles[].id 存在重复: {duplicate_role_ids}")

        role_ids = set(role_id_values)
        unknown: list[str] = []

        for block in self.body:
            if isinstance(block, PipelineBlock):
                for node in block.nodes:
                    if node.role_id not in role_ids:
                        unknown.append(f"pipeline.nodes[role_id={node.role_id!r}]")
                if block.bottleneck_role_id and block.bottleneck_role_id not in role_ids:
                    unknown.append(
                        f"pipeline.bottleneck_role_id={block.bottleneck_role_id!r}"
                    )

        if self.actions is not None:
            for g in self.actions.groups:
                if g.owner_role_id not in role_ids:
                    unknown.append(f"actions.groups[owner_role_id={g.owner_role_id!r}]")

        if unknown:
            raise ValueError(
                "以下字段引用了未在 roles 中声明的 role_id:\n  - "
                + "\n  - ".join(unknown)
                + f"\n\n已声明的 role_ids: {sorted(role_ids)}"
            )
        return self


# ---------- 运行期(非 LLM 输出)----------


class SummaryConfig(BaseModel):
    """generate_summary 的可调参数,与 GenerationConfig 并列。"""

    model_config = {"arbitrary_types_allowed": True}

    model: str = Field(
        default="gpt-4o",
        description="抽取用模型;reasoning 模型(如 gpt-5.5)对深嵌套 schema 更稳",
    )
    request_timeout: float = 60.0
    max_retries: int = 3
    on_progress: Callable[[str], None] | None = None


class SummaryResult(BaseModel):
    """generate_summary 的返回值。

    output_dir 设置时:html_path 是写盘后的实际路径。
    output_dir=None 时:仅返回 html_content,业务方决定怎么落地。
    """

    model_config = {"arbitrary_types_allowed": True}

    spec: SummarySpec | None = None
    """Planner 抽取结果,可审计。skipped=True 时为 None。"""

    html_content: str = ""
    html_path: Path | None = None

    skipped: bool = False
    """True 表示文本不适合做总结图(无 verdict),管线降级。"""
    skip_reason: str | None = None

    usage: TokenUsage = Field(default_factory=TokenUsage)
    duration_seconds: float = 0.0


# ---------- 模式枚举(server 层用)----------


class SummaryMode(str, Enum):
    """HTTP 层的 mode 字段。"""

    diagrams = "diagrams"
    summary = "summary"
    both = "both"
