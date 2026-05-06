"""Markdown 装配:在原文 verbatim 上,按锚点 ID 在准确行号插入 figure 块。

设计原则:
- 原文一字不改,只在行间插入。
- 多个图同锚点时按 plan 顺序累加。
- 失败的图也保留位置占位(HTML 注释),避免静默丢图。
- 所有插入"倒序"应用,避免行号偏移。
"""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple

from text_to_diagrams.markdown.outline import MdOutline
from text_to_diagrams.models import AnchorKind, Plan, RenderOutput


class FigureRef(NamedTuple):
    figure_idx: int
    diagram_type: str
    title: str
    caption: str
    svg_path: str | None  # None = 失败,无 svg 文件
    error: str | None


def _build_block(ref: FigureRef) -> str:
    """构造一个 figure markdown 块:image + 斜体 caption。"""
    if ref.svg_path is None:
        return (
            f"<!-- Figure {ref.figure_idx} · {ref.diagram_type} · 渲染失败: {ref.error} -->"
        )
    alt = f"Figure {ref.figure_idx} · {ref.diagram_type}"
    return f"![{alt}]({ref.svg_path})\n*{ref.caption}*"


def _resolve_insert_after_line(
    anchor_kind: AnchorKind,
    section_id: str | None,
    paragraph_id: str | None,
    outline: MdOutline,
) -> int:
    """返回:在哪一行的"之后"插入。返回值是 0-indexed 行号。"""
    if anchor_kind == AnchorKind.append:
        return len(outline.raw_lines) - 1

    if anchor_kind == AnchorKind.after_heading:
        h = outline.heading(section_id or "")
        return h.line_start  # 紧跟标题行

    if anchor_kind == AnchorKind.end_of_section:
        h = outline.heading(section_id or "")
        # section 结束行是 exclusive,所以插在它前一行之后
        return h.line_end - 1

    if anchor_kind == AnchorKind.after_paragraph:
        p = outline.paragraph(paragraph_id or "")
        return p.line_end - 1

    raise ValueError(f"未知锚点类型: {anchor_kind}")


def assemble_markdown(
    *,
    source_text: str,
    outline: MdOutline,
    plan: Plan,
    outputs: list[RenderOutput],
    figure_paths: list[str | None],
) -> str:
    """主入口。

    figure_paths 与 outputs 一一对应,每项是该图 SVG 文件的相对路径(或 None 表示失败)。
    """
    assert len(figure_paths) == len(outputs)
    lines = list(outline.raw_lines)  # 复制,内含换行符

    # 按 (after_line_idx) 分组待插入的块
    insertions: dict[int, list[str]] = defaultdict(list)

    for i, (output, svg_path) in enumerate(zip(outputs, figure_paths, strict=True), 1):
        spec = output.spec
        ref = FigureRef(
            figure_idx=i,
            diagram_type=spec.type.value,
            title=spec.title,
            caption=spec.caption,
            svg_path=svg_path if output.ok else None,
            error=output.error,
        )
        block = _build_block(ref)

        try:
            after_line = _resolve_insert_after_line(
                spec.anchor.kind,
                spec.anchor.section_id,
                spec.anchor.paragraph_id,
                outline,
            )
        except KeyError as e:
            # 理论上 planner 校验后不会发生;真发生则降级 append 加注释
            insertions[len(lines) - 1].append(
                f"<!-- anchor 解析失败,降级为 append: {e} -->\n{block}"
            )
            continue

        insertions[after_line].append(block)

    # 倒序插入,保证 line_idx 不偏移
    for after_line in sorted(insertions.keys(), reverse=True):
        blocks = insertions[after_line]
        # 拼成 "\n<block>\n\n<block>\n" 形式,前后有空行,避免破坏 markdown 流
        joined = "\n" + "\n\n".join(blocks) + "\n"
        # 在 lines[after_line] 之后插一个新行(它本身可能不带换行符的话先补)
        if after_line < len(lines) and not lines[after_line].endswith("\n"):
            lines[after_line] = lines[after_line] + "\n"
        lines.insert(after_line + 1, joined + "\n")

    return "".join(lines)
