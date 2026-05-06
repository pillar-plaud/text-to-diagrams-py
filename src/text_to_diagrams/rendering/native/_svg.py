"""所有 native renderer 共享的 SVG 拼接工具。

设计:不引第三方 SVG 库,直接拼字符串。原因:
- 模板风格固定(kami),不需要通用 SVG 模型
- 拼字符串调试快、依赖少
- 性能不是瓶颈

约束(对应 diagrams.md § 4):
- 所有坐标必须能被 4 整除 → 用 align4() 强制
- 节点宽 128/144/160 三档 → 用 NODE_WIDTHS 常量
- 节点高 32 / 64 二档 → NODE_HEIGHTS
- 字号 7/9/12 → FONT_SIZES
"""

from __future__ import annotations

import html
from dataclasses import dataclass

from text_to_diagrams.style.tokens import Style

# 设计 token 节
NODE_WIDTHS = (128, 144, 160)
NODE_HEIGHTS_PILL = 32
NODE_HEIGHT_STD = 64
FONT_SIZE_MONO_TINY = 7
FONT_SIZE_MONO_SMALL = 9
FONT_SIZE_NAME = 12
FONT_SIZE_TITLE = 14
FONT_SIZE_AXIS = 8


def align4(v: float) -> int:
    """坐标对齐到 4 像素网格(向下取整);保证 anti-AI-slop floor。"""
    return int(v // 4) * 4


def round4(v: float) -> int:
    """四舍五入到 4 的倍数。"""
    return int(round(v / 4)) * 4


def esc(text: str) -> str:
    """SVG 文本转义(共用 HTML 转义,SVG 接受)。"""
    return html.escape(text or "", quote=True)


# ---------- defs / 公共片段 ----------


def defs_block(s: Style) -> str:
    """通用 <defs>:点纹背景 + 标准 / brand 箭头 marker。"""
    olive = s["olive"]
    brand = s["brand"]
    return f"""  <defs>
    <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">
      <circle cx="1" cy="1" r="0.9" fill="rgba(20,20,19,0.08)"/>
    </pattern>
    <marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
      <polygon points="0 0, 8 3, 0 6" fill="{olive}"/>
    </marker>
    <marker id="arrow-brand" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
      <polygon points="0 0, 8 3, 0 6" fill="{brand}"/>
    </marker>
  </defs>"""


def background_block(s: Style, width: int, height: int, with_dots: bool = True) -> str:
    """parchment 底 + 可选点纹。"""
    paper = s["paper"]
    parts = [f'  <rect width="{width}" height="{height}" fill="{paper}"/>']
    if with_dots:
        parts.append(f'  <rect width="{width}" height="{height}" fill="url(#dots)" opacity="0.55"/>')
    return "\n".join(parts)


# ---------- 文本 ----------


def text(
    *,
    x: int,
    y: int,
    content: str,
    fill: str,
    size: int = FONT_SIZE_NAME,
    family: str = "serif",  # serif | mono
    weight: str | None = None,
    anchor: str = "start",  # start | middle | end
    letter_spacing: float | None = None,
    style: Style | None = None,
) -> str:
    if style is None:
        raise ValueError("style is required")
    fam = style.serif if family == "serif" else style.mono
    attrs = [
        f'x="{x}"',
        f'y="{y}"',
        f'fill="{fill}"',
        f'font-size="{size}"',
        f'font-family="{esc(fam)}"',
    ]
    if weight:
        attrs.append(f'font-weight="{weight}"')
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if letter_spacing:
        attrs.append(f'letter-spacing="{letter_spacing}em"')
    return f'  <text {" ".join(attrs)}>{esc(content)}</text>'


# ---------- 节点 ----------


@dataclass
class NodeBox:
    x: int
    y: int
    width: int
    height: int
    label: str
    sublabel: str | None = None
    type_tag: str | None = None
    is_focal: bool = False
    is_external: bool = False  # 外部节点用 olive 8% fill + stone 描边

    @property
    def cx(self) -> int:
        return self.x + self.width // 2

    @property
    def cy(self) -> int:
        return self.y + self.height // 2

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


def node_rect(node: NodeBox, s: Style) -> list[str]:
    """渲染一个节点矩形 + 内文(可能多行)。"""
    if node.is_focal:
        fill = s["brand-tint"]
        stroke = s["brand"]
        sw = 1.4
        tag_color = s["brand"]
    elif node.is_external:
        fill = "rgba(94,93,89,0.08)"
        stroke = s["stone"]
        sw = 1.0
        tag_color = s["stone"]
    else:
        fill = "#ffffff"
        stroke = s["near-black"]
        sw = 1.0
        tag_color = s["olive"]

    parts = [
        f'  <rect x="{node.x}" y="{node.y}" width="{node.width}" height="{node.height}" '
        f'rx="6" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
    ]

    # 内部文本布局规则:
    # - 仅 label:垂直居中
    # - tag + label:tag 在 14px 左上,label 居中向下偏
    # - tag + label + sublabel:tag 14px,label 中部,sublabel 在 label 下 14px

    has_tag = bool(node.type_tag)
    has_sub = bool(node.sublabel)
    text_x_center = node.cx
    tag_x = node.x + 22

    if has_tag:
        parts.append(
            text(
                x=tag_x,
                y=node.y + 16,
                content=node.type_tag,
                fill=tag_color,
                size=FONT_SIZE_MONO_TINY,
                family="mono",
                letter_spacing=0.15,
                style=s,
            )
        )

    # label y 计算
    if not has_tag and not has_sub:
        label_y = node.y + node.height // 2 + 4
    elif has_tag and not has_sub:
        label_y = node.y + node.height // 2 + 8
    elif not has_tag and has_sub:
        label_y = node.y + node.height // 2 - 2
    else:  # 都有
        label_y = node.y + node.height // 2 + 4

    parts.append(
        text(
            x=text_x_center,
            y=label_y,
            content=node.label,
            fill=s["near-black"],
            size=FONT_SIZE_NAME,
            family="serif",
            weight="600",
            anchor="middle",
            style=s,
        )
    )

    if has_sub:
        sub_y = label_y + 16
        parts.append(
            text(
                x=text_x_center,
                y=sub_y,
                content=node.sublabel,
                fill=s["brand"] if node.is_focal else s["olive"],
                size=FONT_SIZE_MONO_SMALL,
                family="mono" if node.is_focal else "serif",
                anchor="middle",
                style=s,
            )
        )
    return parts


# ---------- 连接线 ----------


def line_segment(
    x1: int, y1: int, x2: int, y2: int, s: Style, focal: bool = False
) -> str:
    color = s["brand"] if focal else s["olive"]
    sw = 1.4 if focal else 1.2
    return f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"/>'


def chevron(x: int, y: int, s: Style, focal: bool = False) -> str:
    """箭头端(向下),x,y 是箭头尖端。"""
    color = s["brand"] if focal else s["olive"]
    return (
        f'  <path d="M {x - 5},{y - 4} L {x},{y} L {x + 5},{y - 4}" '
        f'fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round"/>'
    )


# ---------- 包外壳 ----------


def svg_envelope(*, view_w: int, view_h: int, body: str) -> str:
    """把 body 字符串包进 <svg viewBox="...">。"""
    return (
        f'<svg viewBox="0 0 {view_w} {view_h}" xmlns="http://www.w3.org/2000/svg">\n'
        f"{body}\n"
        f"</svg>"
    )


def title_text(title: str, view_w: int, s: Style) -> str:
    return text(
        x=view_w // 2,
        y=28,
        content=title,
        fill=s["near-black"],
        size=FONT_SIZE_TITLE,
        family="serif",
        weight="600",
        anchor="middle",
        letter_spacing=0.04,
        style=s,
    )


def caption_text(caption: str, view_w: int, view_h: int, s: Style) -> str:
    return text(
        x=view_w // 2,
        y=view_h - 20,
        content=caption,
        fill=s["stone"],
        size=FONT_SIZE_MONO_SMALL,
        family="serif",
        anchor="middle",
        style=s,
    )


def legend_separator(view_w: int, y: int, s: Style) -> str:
    return f'  <line x1="40" y1="{y}" x2="{view_w - 40}" y2="{y}" stroke="rgba(20,20,19,0.10)" stroke-width="0.8"/>'
