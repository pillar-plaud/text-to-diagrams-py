"""SVG 输出的轻量校验。

MVP 阶段只做"必须能解析 + 必须包含 <svg> 根 + viewBox 存在"这三件事。
4px 整除、focal 元素数量等更严格的检查留给后续迭代。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

# 容忍 LLM 在 SVG 前后输出 markdown 围栏
_FENCE_RE = re.compile(r"```(?:svg|html|xml)?\s*\n?(.*?)```", re.DOTALL)
_SVG_BLOCK_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL | re.IGNORECASE)


@dataclass
class SvgCheckReport:
    valid: bool
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def extract_svg_block(raw: str) -> str | None:
    """从 LLM 返回中抽出 <svg>...</svg> 块。允许外面包 markdown 围栏。"""
    if not raw:
        return None
    # 先尝试剥围栏
    m = _FENCE_RE.search(raw)
    if m:
        inside = m.group(1)
        m2 = _SVG_BLOCK_RE.search(inside)
        if m2:
            return m2.group(0)
    # 直接找 <svg>
    m3 = _SVG_BLOCK_RE.search(raw)
    if m3:
        return m3.group(0)
    return None


def validate_svg(svg: str, *, expected_viewbox: str | None = None) -> SvgCheckReport:
    """对 svg 字符串做基本校验。"""
    report = SvgCheckReport(valid=True)

    if not svg or "<svg" not in svg:
        report.valid = False
        report.issues.append("没有找到 <svg> 根元素")
        return report

    # XML 合法性
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        report.valid = False
        report.issues.append(f"SVG XML 解析失败: {e}")
        return report

    tag = root.tag.split("}")[-1]
    if tag != "svg":
        report.valid = False
        report.issues.append(f"根元素不是 <svg>,而是 <{tag}>")
        return report

    vb = root.attrib.get("viewBox")
    if not vb:
        report.warnings.append("缺少 viewBox 属性")
    elif expected_viewbox and vb.strip() != expected_viewbox.strip():
        report.warnings.append(
            f"viewBox 与模板默认不一致: got={vb!r}, expected={expected_viewbox!r}"
        )

    return report
