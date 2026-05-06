"""LLM 渲染输出的几何校验。

只对 LLM 渲染的图启用,native 渲染走算法,不需要这层。
检查:
- viewBox 越界(x<0 / x+w > view_w / y<0 / y+h > view_h)
- 同 y 行 rect 水平重叠
- 4px 网格对齐(diagrams.md §4 硬约束)
- 焦点元素数量 ≤ 2(focal 规则)

实现思路:正则提取 <rect>,不依赖完整 XML parser(LLM 输出偶尔 XML 不严格,
但语法上 <rect> 标签往往是干净的;严格 XML 校验由 svg_validator.py 负责)。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ----- 数据模型 -----


@dataclass
class Rect:
    x: int
    y: int
    width: int
    height: int
    fill: str | None = None
    stroke: str | None = None

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height


@dataclass
class GeometryIssue:
    code: str  # "oob_left" / "oob_right" / "oob_top" / "oob_bottom" / "overlap" / "grid" / "focal"
    message: str  # 给 LLM 看的反馈

    def __str__(self) -> str:
        return self.message


@dataclass
class GeometryReport:
    issues: list[GeometryIssue] = field(default_factory=list)
    rect_count: int = 0
    view_w: int = 0
    view_h: int = 0

    @property
    def is_clean(self) -> bool:
        return not self.issues


# ----- 解析 -----

_VIEWBOX_RE = re.compile(r'viewBox="0\s+0\s+(\d+)\s+(\d+)"')

# 抓 rect 的属性。LLM 可能用 ' 或 ",顺序也不固定 → 用 dict 解析
_RECT_RE = re.compile(r"<rect\b([^>]+)/?>", re.IGNORECASE)
_ATTR_RE = re.compile(r"""(\w+)\s*=\s*["']([^"']*)["']""")


def _parse_attrs(attrs_str: str) -> dict[str, str]:
    return {m.group(1).lower(): m.group(2) for m in _ATTR_RE.finditer(attrs_str)}


def parse_viewbox(svg: str) -> tuple[int, int]:
    """返回 (view_w, view_h);找不到返回 (0, 0)。"""
    m = _VIEWBOX_RE.search(svg)
    if not m:
        return 0, 0
    return int(m.group(1)), int(m.group(2))


def parse_rects(svg: str, *, exclude_background: bool = True) -> list[Rect]:
    """提取所有 <rect> 元素。background_block 写的两块全画布矩形会被排除。"""
    view_w, view_h = parse_viewbox(svg)
    rects: list[Rect] = []
    for m in _RECT_RE.finditer(svg):
        attrs = _parse_attrs(m.group(1))
        try:
            x = int(float(attrs.get("x", "0")))
            y = int(float(attrs.get("y", "0")))
            w_str = attrs.get("width", "0")
            h_str = attrs.get("height", "0")
            # 处理 width="100%" 这种背景写法
            if w_str.endswith("%") or h_str.endswith("%"):
                if exclude_background:
                    continue
                w, h = view_w, view_h
            else:
                w = int(float(w_str))
                h = int(float(h_str))
        except (ValueError, TypeError):
            continue

        # 全画布矩形(背景)
        if exclude_background and w == view_w and h == view_h and view_w > 0:
            continue

        rects.append(
            Rect(
                x=x, y=y, width=w, height=h,
                fill=attrs.get("fill"),
                stroke=attrs.get("stroke"),
            )
        )
    return rects


# ----- 检查项 -----


def _check_bounds(rect: Rect, view_w: int, view_h: int) -> list[GeometryIssue]:
    issues: list[GeometryIssue] = []
    if rect.x < 0:
        issues.append(GeometryIssue(
            "oob_left",
            f"<rect x={rect.x} ...> 出左界(应 ≥ 0)"
        ))
    if rect.right > view_w:
        issues.append(GeometryIssue(
            "oob_right",
            f"<rect x={rect.x} width={rect.width}>(右边={rect.right})出右界,viewBox 宽 {view_w}"
        ))
    if rect.y < 0:
        issues.append(GeometryIssue(
            "oob_top",
            f"<rect y={rect.y} ...> 出上界(应 ≥ 0)"
        ))
    if rect.bottom > view_h:
        issues.append(GeometryIssue(
            "oob_bottom",
            f"<rect y={rect.y} height={rect.height}>(底={rect.bottom})出下界,viewBox 高 {view_h}",
        ))
    return issues


def _check_overlap(rects: list[Rect]) -> list[GeometryIssue]:
    """同一 y 行的水平重叠。容差 4px(同 y 行算同行)。装饰性薄矩形跳过。"""
    issues: list[GeometryIssue] = []
    by_y: dict[int, list[Rect]] = {}
    for r in rects:
        if _is_decorative(r):
            continue
        # 4px 容差归并
        bucket = (r.y // 4) * 4
        by_y.setdefault(bucket, []).append(r)

    for y, row in by_y.items():
        if len(row) < 2:
            continue
        row_sorted = sorted(row, key=lambda r: r.x)
        for a, b in zip(row_sorted, row_sorted[1:]):
            if a.right > b.x:
                overlap_px = a.right - b.x
                issues.append(GeometryIssue(
                    "overlap",
                    f"y={y} 行 <rect>(x={a.x},+{a.width})与 <rect>(x={b.x},+{b.width})"
                    f"重叠 {overlap_px}px"
                ))
    return issues


def _is_decorative(r: Rect) -> bool:
    """1-3 像素宽/高的薄矩形通常是装饰(分隔线、accent 条),不参与 4px 网格 / 重叠检查。"""
    return r.width < 4 or r.height < 4


def _check_grid(rects: list[Rect]) -> list[GeometryIssue]:
    """4px 网格(diagrams.md §4 硬约束)。装饰性薄矩形跳过。"""
    issues: list[GeometryIssue] = []
    for r in rects:
        if _is_decorative(r):
            continue
        offenders = []
        if r.x % 4:
            offenders.append(f"x={r.x}")
        if r.y % 4:
            offenders.append(f"y={r.y}")
        if r.width % 4:
            offenders.append(f"width={r.width}")
        if r.height % 4:
            offenders.append(f"height={r.height}")
        if offenders:
            issues.append(GeometryIssue(
                "grid",
                f"<rect>(x={r.x},y={r.y},w={r.width},h={r.height})违反 4px 网格: "
                + ", ".join(offenders),
            ))
    return issues


def _normalize_color(c: str | None) -> str:
    if not c:
        return ""
    return c.strip().lower()


def _check_focal_count(
    rects: list[Rect], brand_stroke: str, brand_tint_fill: str
) -> list[GeometryIssue]:
    """焦点元素 1-2 个;> 2 算违规(焦点稀释)。"""
    brand_low = _normalize_color(brand_stroke)
    tint_low = _normalize_color(brand_tint_fill)
    focal_count = sum(
        1
        for r in rects
        if _normalize_color(r.stroke) == brand_low
        and _normalize_color(r.fill) == tint_low
    )
    if focal_count > 2:
        return [GeometryIssue(
            "focal",
            f"焦点元素数 = {focal_count}(brand 描边 + brand-tint 填充的 rect),"
            f"焦点规则要求 1-2 个;请把多余的改成中性配色(白底+near-black 描边)",
        )]
    return []


# ----- 主入口 -----


def check_geometry(
    svg: str,
    *,
    brand_color: str = "#1B365D",
    brand_tint: str = "#EEF2F7",
) -> GeometryReport:
    """主入口。校验 svg 字符串,返回所有问题(空 list = 干净)。"""
    if not svg or "<svg" not in svg:
        return GeometryReport()

    view_w, view_h = parse_viewbox(svg)
    rects = parse_rects(svg)
    report = GeometryReport(rect_count=len(rects), view_w=view_w, view_h=view_h)

    if view_w == 0 or view_h == 0:
        return report  # 没 viewBox 没法检查,留给 svg_validator 报

    # 1. 越界 + 网格 是 per-rect 检查
    for r in rects:
        report.issues.extend(_check_bounds(r, view_w, view_h))
        report.issues.extend(_check_grid([r]))

    # 2. 同行重叠
    report.issues.extend(_check_overlap(rects))

    # 3. 焦点数
    report.issues.extend(_check_focal_count(rects, brand_color, brand_tint))

    return report


def format_geometry_feedback(report: GeometryReport, *, max_issues: int = 6) -> str:
    """把 issues 拼成给 LLM 看的反馈文本。截到前 max_issues 条避免反馈过长。"""
    if not report.issues:
        return ""

    # 按 code 分组,每组只举前 2 例
    by_code: dict[str, list[GeometryIssue]] = {}
    for i in report.issues:
        by_code.setdefault(i.code, []).append(i)

    code_label = {
        "oob_left": "出左界",
        "oob_right": "出右界",
        "oob_top": "出上界",
        "oob_bottom": "出下界",
        "overlap": "节点重叠",
        "grid": "未对齐 4px 网格",
        "focal": "焦点过多",
    }

    lines = [
        f"上次返回的 SVG 存在 {len(report.issues)} 处几何问题,请重新输出修正后的 <svg>。",
        f"viewBox: 0 0 {report.view_w} {report.view_h};rect 数: {report.rect_count}。",
        "",
        "## 修复建议(按问题类型)",
    ]

    if "oob_bottom" in by_code:
        lines.append(
            "- **若内容过多放不下**: 优先**扩 viewBox 高度**(改 viewBox=\"0 0 W H\" 的 H 值,"
            "改成能容纳所有节点的高度,4 整除即可),不要硬塞溢出。"
        )
    if "oob_right" in by_code:
        lines.append(
            "- **若内容横向过宽**: 扩 viewBox 宽度,或把节点宽度从 160→144→128 三档里降一档。"
        )
    if "overlap" in by_code:
        lines.append(
            "- **节点重叠**: 调整其中一方的 x 坐标让出空间;或减少 layer 内节点数;"
            "或改用更紧凑的层级布局。"
        )
    if "grid" in by_code:
        lines.append(
            "- **4px 网格**: 所有 x/y/width/height 必须能被 4 整除(向上或向下取整到 4 的倍数)。"
        )
    if "focal" in by_code:
        lines.append(
            "- **焦点过多**: 焦点规则要求 1-2 个 brand-tint 节点,其他改成 fill=\"#ffffff\" "
            "stroke=\"#141413\"(白底+near-black)。"
        )

    lines.append("")
    lines.append(f"## 具体问题(最多列 {max_issues} 条)")
    shown = 0
    for code, items in by_code.items():
        for i in items[:2]:  # 每组最多列 2 条
            if shown >= max_issues:
                break
            lines.append(f"- [{code_label.get(code, code)}] {i.message}")
            shown += 1
        if shown >= max_issues:
            break

    lines.append("")
    lines.append(
        "请输出修正后的 `<svg>...</svg>` 块。**不要任何前后说明文字,不要 markdown 围栏**。"
    )
    return "\n".join(lines)
