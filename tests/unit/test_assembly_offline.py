"""离线测试 assembly 链路。不调用 LLM,纯本地构造 Plan + 假 SVG,
验证 markdown 锚点插入逻辑、失败 figure 占位都对。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from text_to_diagrams.assembly.markdown_doc import assemble_markdown
from text_to_diagrams.markdown.outline import parse_outline
from text_to_diagrams.models import (
    Anchor,
    AnchorKind,
    DiagramSpec,
    DiagramType,
    Plan,
    RenderOutput,
)

SAMPLE_MD = """# 系统设计

总体架构包含 master agent 与多个 worker agent。

## 架构层级

最上层是 master agent,下层是 worker agent。

## 数据流

请求由 master agent 接收后分发。

# 待办

- 完成 PoC
- 撰写文档
"""


FAKE_SVG = '<svg viewBox="0 0 860 520" xmlns="http://www.w3.org/2000/svg"><rect width="100%" height="100%" fill="#f5f4ed"/><text x="40" y="40">FAKE</text></svg>'


def _build_plan(outline) -> tuple[Plan, list[RenderOutput]]:
    h_arch = next(h for h in outline.headings if "架构层级" in h.text)
    h_flow = next(h for h in outline.headings if "数据流" in h.text)
    h_todo = next(h for h in outline.headings if "待办" in h.text)

    diagrams = [
        DiagramSpec(
            type=DiagramType.architecture,
            title="系统组件",
            caption="master agent 是焦点。",
            focal_element="master agent",
            content={"nodes": ["master", "worker-1", "worker-2"]},
            anchor=Anchor(kind=AnchorKind.end_of_section, section_id=h_arch.id),
        ),
        DiagramSpec(
            type=DiagramType.flowchart,
            title="请求路径",
            caption="分发决策是焦点。",
            focal_element="dispatch",
            content={"steps": ["receive", "dispatch", "execute"]},
            anchor=Anchor(kind=AnchorKind.after_heading, section_id=h_flow.id),
        ),
        DiagramSpec(
            type=DiagramType.tree,
            title="任务清单",
            caption="PoC 是焦点。",
            focal_element="PoC",
            content={"items": ["PoC", "doc"]},
            anchor=Anchor(kind=AnchorKind.end_of_section, section_id=h_todo.id),
        ),
    ]
    plan = Plan(
        page_title="系统设计图集",
        rationale="三张图分别覆盖组件、流程、任务。",
        diagrams=diagrams,
    )
    outputs = [
        RenderOutput(figure_idx=i + 1, spec=d, svg=FAKE_SVG, error=None)
        for i, d in enumerate(diagrams)
    ]
    return plan, outputs


def test_outline_parses_sample():
    o = parse_outline(SAMPLE_MD)
    assert any("架构层级" in h.text for h in o.headings)
    assert any("数据流" in h.text for h in o.headings)
    assert any("待办" in h.text for h in o.headings)


def test_markdown_anchor_insertion_order_and_position():
    o = parse_outline(SAMPLE_MD)
    plan, outputs = _build_plan(o)
    paths = [f"out/figure-{i+1}-{o.spec.type.value}.svg" for i, o in enumerate(outputs)]
    md = assemble_markdown(
        source_text=SAMPLE_MD,
        outline=o,
        plan=plan,
        outputs=outputs,
        figure_paths=paths,
    )

    # 原文一字不少
    for line in SAMPLE_MD.splitlines():
        if line.strip():
            assert line in md, f"原文行丢失: {line!r}"

    # 三个 figure 都进去了
    assert "Figure 1 · architecture" in md
    assert "Figure 2 · flowchart" in md
    assert "Figure 3 · tree" in md

    # 顺序检查:架构图在数据流之前,数据流在待办之前
    p1 = md.find("Figure 1 · architecture")
    p2 = md.find("Figure 2 · flowchart")
    p3 = md.find("Figure 3 · tree")
    assert p1 < p2 < p3

    # 架构图(end-of-section)在 "## 架构层级" 之后、"## 数据流" 之前
    assert md.find("## 架构层级") < p1 < md.find("## 数据流")
    # 流程图(after-heading)紧跟 ## 数据流
    assert md.find("## 数据流") < p2 < md.find("# 待办")
    # 待办图(end-of-section)在 # 待办 之后(它是末节,所以在文末)
    assert md.find("# 待办") < p3


def test_markdown_failed_render_leaves_html_comment():
    o = parse_outline(SAMPLE_MD)
    plan, outputs = _build_plan(o)
    # 让第二张图失败
    outputs[1] = RenderOutput(
        figure_idx=2, spec=outputs[1].spec, svg=None, error="LLM timeout"
    )
    paths = ["out/figure-1-architecture.svg", None, "out/figure-3-tree.svg"]
    md = assemble_markdown(
        source_text=SAMPLE_MD,
        outline=o,
        plan=plan,
        outputs=outputs,
        figure_paths=paths,
    )
    assert "<!-- Figure 2 · flowchart · 渲染失败: LLM timeout -->" in md
    assert "Figure 1 · architecture" in md
    assert "Figure 3 · tree" in md


if __name__ == "__main__":
    test_outline_parses_sample()
    print("✓ outline parses sample")
    test_markdown_anchor_insertion_order_and_position()
    print("✓ markdown anchor insertion order + position")
    test_markdown_failed_render_leaves_html_comment()
    print("✓ failed render leaves html comment in markdown")
    print("\nall offline tests passed")
