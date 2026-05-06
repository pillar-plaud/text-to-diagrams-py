"""把源 markdown 解析成可寻址的大纲(headings + paragraphs),供 Planner 选锚点。

设计:用 markdown-it-py 拿 token 流,只挑顶层 block,确保不会把锚点落在
fenced code、list 内部、frontmatter 等"原子块"中间。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from markdown_it import MarkdownIt

_FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
_PARAGRAPH_EXCERPT_LEN = 80


@dataclass
class MdHeading:
    id: str
    level: int
    text: str
    line_start: int  # 0-indexed,标题行
    line_end: int  # exclusive,该 section 结束行(遇到同级或更高级标题截止,或文件末)


@dataclass
class MdParagraph:
    id: str
    line_start: int
    line_end: int  # exclusive,paragraph 块的结束行
    section_id: str | None  # 所属 section,顶层(无任何 heading 之前)为 None
    excerpt: str  # 前 80 字,做语义提示
    block_kind: str  # paragraph / list / fence / table / blockquote 等,做调试用


@dataclass
class MdOutline:
    raw_text: str
    raw_lines: list[str]  # 含换行符,len == 物理行数
    frontmatter_end: int  # 0-indexed,frontmatter 后第一行;无 frontmatter 时 = 0
    headings: list[MdHeading] = field(default_factory=list)
    paragraphs: list[MdParagraph] = field(default_factory=list)

    def heading(self, hid: str) -> MdHeading:
        for h in self.headings:
            if h.id == hid:
                return h
        raise KeyError(f"heading id 不存在: {hid}")

    def paragraph(self, pid: str) -> MdParagraph:
        for p in self.paragraphs:
            if p.id == pid:
                return p
        raise KeyError(f"paragraph id 不存在: {pid}")

    def to_prompt_block(self, max_paragraphs_per_section: int = 12) -> str:
        """渲染成 prompt 里的"锚点候选"块,给 LLM 看。

        每行格式:
          [h-3] L11 H2 技术架构介绍
              [p-7] L13: 架构层级:新的 agent 架构最上层是 Sigma agent...
              [p-8] L15: 意图识别不确定:master agent...
        """
        # 把 paragraphs 按 section 分组
        by_section: dict[str | None, list[MdParagraph]] = {}
        for p in self.paragraphs:
            by_section.setdefault(p.section_id, []).append(p)

        lines: list[str] = []
        # 顶层(无 heading)的段落
        if None in by_section:
            for p in by_section[None][:max_paragraphs_per_section]:
                lines.append(f"  [{p.id}] L{p.line_start} {p.block_kind}: {p.excerpt}")

        for h in self.headings:
            lines.append(f"[{h.id}] L{h.line_start} H{h.level} {h.text}")
            for p in by_section.get(h.id, [])[:max_paragraphs_per_section]:
                lines.append(f"    [{p.id}] L{p.line_start} {p.block_kind}: {p.excerpt}")
        return "\n".join(lines)


def _excerpt(text: str, n: int = _PARAGRAPH_EXCERPT_LEN) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    return text[:n].rstrip() + "…"


def _strip_frontmatter(text: str) -> tuple[str, int]:
    """剥离 YAML frontmatter。返回(剩余文本, frontmatter 后的行号)。"""
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return text, 0
    fm = m.group(0)
    line_count = fm.count("\n")
    return text[m.end():], line_count


def parse_outline(text: str) -> MdOutline:
    """主入口:把 markdown 文本解析成 MdOutline。

    输入文本会保持原貌不变,所有行号都对齐原始文本。
    """
    raw_lines = text.splitlines(keepends=True) or [""]
    body, fm_end = _strip_frontmatter(text)

    md = MarkdownIt("commonmark", {"html": True})
    md.enable(["table"])  # GFM table 支持
    tokens = md.parse(body)

    headings: list[MdHeading] = []
    paragraphs: list[MdParagraph] = []
    current_section_id: str | None = None
    heading_counter = 0
    para_counter = 0
    # heading 栈用于计算 section 终点
    open_heading_stack: list[MdHeading] = []

    i = 0
    while i < len(tokens):
        tok = tokens[i]

        # heading_open / inline / heading_close 三件套
        if tok.type == "heading_open":
            level = int(tok.tag[1])  # h1 -> 1
            inline = tokens[i + 1]
            heading_text = (inline.content or "").strip()
            heading_counter += 1
            hid = f"h-{heading_counter}"
            line_start = (tok.map[0] if tok.map else 0) + fm_end
            # 关闭所有同级或更深级的栈顶
            while open_heading_stack and open_heading_stack[-1].level >= level:
                closed = open_heading_stack.pop()
                closed.line_end = line_start
            h = MdHeading(
                id=hid,
                level=level,
                text=heading_text,
                line_start=line_start,
                line_end=len(raw_lines),  # 暂定到文件末,后面被覆盖
            )
            headings.append(h)
            open_heading_stack.append(h)
            current_section_id = hid
            i += 3
            continue

        # 顶层 block:paragraph / fence / bullet_list / ordered_list / table / blockquote / hr
        if tok.level == 0 and tok.type.endswith("_open") and tok.type != "heading_open":
            block_kind = tok.type.removesuffix("_open")
            block_start = (tok.map[0] if tok.map else 0) + fm_end
            block_end = (tok.map[1] if tok.map else block_start + 1) + fm_end
            # 收集该块内的纯文本作 excerpt
            text_chunks: list[str] = []
            depth = 1
            j = i + 1
            while j < len(tokens) and depth > 0:
                t = tokens[j]
                if t.type == tok.type:
                    depth += 1
                elif t.type == block_kind + "_close":
                    depth -= 1
                if t.type == "inline" and t.content:
                    text_chunks.append(t.content)
                elif t.type == "text" and t.content:
                    text_chunks.append(t.content)
                j += 1
            excerpt = _excerpt(" ".join(text_chunks))
            para_counter += 1
            paragraphs.append(
                MdParagraph(
                    id=f"p-{para_counter}",
                    line_start=block_start,
                    line_end=block_end,
                    section_id=current_section_id,
                    excerpt=excerpt or f"<{block_kind}>",
                    block_kind=block_kind,
                )
            )
            i = j
            continue

        # 顶层自闭合 token:fence / hr / html_block
        if tok.level == 0 and tok.type in ("fence", "hr", "html_block", "code_block"):
            block_kind = tok.type
            block_start = (tok.map[0] if tok.map else 0) + fm_end
            block_end = (tok.map[1] if tok.map else block_start + 1) + fm_end
            content = (tok.content or "").strip().splitlines()
            first_line = content[0] if content else f"<{block_kind}>"
            para_counter += 1
            paragraphs.append(
                MdParagraph(
                    id=f"p-{para_counter}",
                    line_start=block_start,
                    line_end=block_end,
                    section_id=current_section_id,
                    excerpt=_excerpt(first_line),
                    block_kind=block_kind,
                )
            )
            i += 1
            continue

        i += 1

    # 关闭剩余的 heading
    for h in open_heading_stack:
        h.line_end = len(raw_lines)

    return MdOutline(
        raw_text=text,
        raw_lines=raw_lines,
        frontmatter_end=fm_end,
        headings=headings,
        paragraphs=paragraphs,
    )
