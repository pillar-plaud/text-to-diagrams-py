"""每个 native 渲染类型的 content 载荷 schema。

planner 看到这些 schema 引导 LLM 输出对的形状,native renderer 用这些 schema
反序列化 + 校验 spec.content。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ---------- tree ----------


class TreeNode(BaseModel):
    """树节点。children 嵌套表达层级,无需显式 parent 字段。"""

    id: str
    label: str
    sublabel: str | None = None
    type_tag: str | None = Field(
        default=None,
        description="节点类型标签,如 'TEAM' / 'MEMBER' / 'GROUP',mono 字体显示在节点头部",
    )
    children: list[TreeNode] = Field(default_factory=list)


class TreeContent(BaseModel):
    root: TreeNode
    focal_id: str | None = Field(
        default=None,
        description="哪个节点(任意层级)戴焦点色;不填则不高亮任何节点",
    )


# ---------- layer-stack ----------


class Layer(BaseModel):
    label: str
    sublabel: str | None = None
    is_focal: bool = False


class LayerStackContent(BaseModel):
    layers: list[Layer] = Field(description="从顶到底的层列表")
    axis_label: str | None = Field(
        default=None,
        description="左侧纵向轴标签,如 'ABSTRACTION ↑'",
    )


# ---------- pyramid ----------


class PyramidLayer(BaseModel):
    label: str
    value: float | None = Field(
        default=None,
        description="用于按比例缩窄宽度;不填则线性递减",
    )
    sublabel: str | None = None
    is_focal: bool = False


class PyramidContent(BaseModel):
    layers: list[PyramidLayer] = Field(description="从顶端(apex)到底部(base)的层列表")
    orientation: Literal["pyramid", "funnel"] = "pyramid"
    axis_label: str | None = None


# ---------- timeline ----------


class TimelineEvent(BaseModel):
    date: str = Field(description="时间标签,如 'Q1 2025' 或 '2025-03'")
    label: str
    sublabel: str | None = None
    is_focal: bool = False


class TimelineContent(BaseModel):
    events: list[TimelineEvent]
    axis_label: str | None = None


# ---------- swimlane ----------


class SwimlaneStep(BaseModel):
    label: str
    sublabel: str | None = None
    is_focal: bool = False


class Swimlane(BaseModel):
    role: str = Field(description="泳道角色名,显示在左侧")
    steps: list[SwimlaneStep | None] = Field(
        description="按列对齐的步骤;某列该角色无操作时填 None"
    )


class SwimlaneContent(BaseModel):
    column_labels: list[str] = Field(description="列标签,如 ['Step 1', 'Step 2', ...]")
    lanes: list[Swimlane] = Field(description="泳道列表;每条 lane.steps 长度必须等于 column_labels")


# ---------- bar-chart ----------


class BarItem(BaseModel):
    label: str
    value: float
    is_focal: bool = False


class BarChartContent(BaseModel):
    items: list[BarItem]
    y_max: float | None = Field(default=None, description="y 轴上界;None 自动取 max * 1.15")
    y_label: str | None = None


# ---------- line-chart ----------


class LineSeries(BaseModel):
    label: str
    values: list[float]
    is_focal: bool = False


class LineChartContent(BaseModel):
    x_labels: list[str]
    series: list[LineSeries] = Field(description="每个 series 的 values 长度必须等于 x_labels")
    y_max: float | None = None
    y_label: str | None = None


# ---------- donut-chart ----------


class DonutSlice(BaseModel):
    label: str
    percentage: float = Field(description="0~100,所有 slice 应大致加起来 = 100")
    is_focal: bool = False


class DonutChartContent(BaseModel):
    slices: list[DonutSlice]
    center_label: str | None = None
    center_sublabel: str | None = None


# ---------- waterfall ----------


class WaterfallStep(BaseModel):
    label: str
    delta: float = Field(description="该步贡献值;首步通常是初始基线,可以为正")
    is_total: bool = Field(default=False, description="是否是合计柱(从 0 到累计值)")


class WaterfallContent(BaseModel):
    steps: list[WaterfallStep]
    y_label: str | None = None


# ---------- candlestick ----------


class Candle(BaseModel):
    label: str
    open: float
    high: float
    low: float
    close: float


class CandlestickContent(BaseModel):
    candles: list[Candle]
    y_label: str | None = None


# ---------- 注册表(类型→schema)----------

NATIVE_CONTENT_SCHEMAS: dict[str, type[BaseModel]] = {
    "tree": TreeContent,
    "layer-stack": LayerStackContent,
    "pyramid": PyramidContent,
    "timeline": TimelineContent,
    "swimlane": SwimlaneContent,
    "bar-chart": BarChartContent,
    "line-chart": LineChartContent,
    "donut-chart": DonutChartContent,
    "waterfall": WaterfallContent,
    "candlestick": CandlestickContent,
}
