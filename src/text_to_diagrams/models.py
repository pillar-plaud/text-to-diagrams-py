"""核心数据模型。Pydantic 用于 LLM 结构化输出与运行期校验。"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class DiagramType(str, Enum):
    """目录里的 17 种图。值与 templates/<name>.html 文件名一致。"""

    architecture = "architecture"
    flowchart = "flowchart"
    sequence = "sequence"
    er = "er"
    quadrant = "quadrant"
    pyramid = "pyramid"
    bar_chart = "bar-chart"
    line_chart = "line-chart"
    donut_chart = "donut-chart"
    state_machine = "state-machine"
    timeline = "timeline"
    swimlane = "swimlane"
    tree = "tree"
    layer_stack = "layer-stack"
    venn = "venn"
    candlestick = "candlestick"
    waterfall = "waterfall"

    @property
    def display_name(self) -> str:
        return {
            "architecture": "Architecture",
            "flowchart": "Flowchart",
            "sequence": "Sequence",
            "er": "ER / Data model",
            "quadrant": "Quadrant",
            "pyramid": "Pyramid",
            "bar-chart": "Bar chart",
            "line-chart": "Line chart",
            "donut-chart": "Donut chart",
            "state-machine": "State machine",
            "timeline": "Timeline",
            "swimlane": "Swimlane",
            "tree": "Tree",
            "layer-stack": "Layer stack",
            "venn": "Venn",
            "candlestick": "Candlestick",
            "waterfall": "Waterfall",
        }[self.value]


class AnchorKind(str, Enum):
    end_of_section = "end-of-section"
    after_heading = "after-heading"
    after_paragraph = "after-paragraph"
    append = "append"


class Anchor(BaseModel):
    """图块在源 markdown 中的插入位置,引用 outline 里的 ID。"""

    kind: AnchorKind
    section_id: str | None = Field(
        default=None,
        description="end-of-section / after-heading 时必填,引用 MdOutline.headings 里的 id",
    )
    paragraph_id: str | None = Field(
        default=None,
        description="after-paragraph 时必填,引用 MdOutline.paragraphs 里的 id",
    )

    @model_validator(mode="after")
    def _check_target(self) -> Anchor:
        if self.kind in (AnchorKind.end_of_section, AnchorKind.after_heading):
            if not self.section_id:
                raise ValueError(f"{self.kind.value} 锚点需要 section_id")
        elif self.kind == AnchorKind.after_paragraph:
            if not self.paragraph_id:
                raise ValueError("after-paragraph 锚点需要 paragraph_id")
        return self


class DiagramSpec(BaseModel):
    """单张图的规划结果。Renderer 消费这个对象。"""

    type: DiagramType
    title: str = Field(description="图的标题,显示在 figure block 顶部")
    caption: str = Field(description="斜体一句话说明,讲焦点元素为什么是焦点")
    focal_element: str = Field(description="哪个节点/元素戴焦点色,简短描述")
    content: dict[str, Any] = Field(
        default_factory=dict,
        description="类型特化的内容载荷:节点列表、边、数据点等。Renderer 知道怎么用。",
    )
    anchor: Anchor


class Plan(BaseModel):
    """规划阶段的全部输出。"""

    page_title: str
    rationale: str = Field(description="LLM 对图集的简短说明,目前作为 plan 元信息保留供审计;不渲染到 markdown")
    section_groupings: list[str] | None = Field(
        default=None,
        description="超过 6 张图时按源文档章节分组,每个 string 是一个组的标题",
    )
    diagrams: list[DiagramSpec]


# ---------- 运行期(非 LLM 输出) ----------


class RenderError(BaseModel):
    figure_idx: int
    diagram_type: str
    error: str


class RenderOutput(BaseModel):
    """单张图渲染结果。失败时 svg=None。"""

    figure_idx: int
    spec: DiagramSpec
    svg: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.svg is not None


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_prompt_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def add(self, other: TokenUsage) -> None:
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.cached_prompt_tokens += other.cached_prompt_tokens


class GenerationConfig(BaseModel):
    """业务侧调用时的所有可调参数。"""

    model_config = {"arbitrary_types_allowed": True}

    model: str = "gpt-4o"
    planner_model: str | None = Field(
        default=None,
        description="None 表示与 model 相同。可以让 planner 用更强的模型。",
    )
    max_concurrency: int = 8
    request_timeout: float = 60.0
    max_retries: int = 3
    on_progress: Callable[[str], None] | None = Field(
        default=None,
        description="进度事件回调,接收一个字符串描述当前阶段。",
    )


class GenerationResult(BaseModel):
    """generate_diagrams 的返回值。

    output_dir 设置时:markdown_path 与 svg_paths 是写盘后的实际路径。
    output_dir=None 时:仅返回 markdown_content + svgs(原始 SVG 字符串列表),
    业务方需要自己决定怎么处理(写盘 / 上传 / 嵌 data URL)。
    """

    model_config = {"arbitrary_types_allowed": True}

    plan: Plan
    markdown_path: Path | None = None
    svg_paths: list[Path] = Field(default_factory=list)
    markdown_content: str = ""
    svgs: list[str] = Field(default_factory=list)
    errors: list[RenderError] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    duration_seconds: float = 0.0


# 便于在 prompt 里枚举的 17 个 type
ALL_DIAGRAM_TYPES: list[str] = [t.value for t in DiagramType]
