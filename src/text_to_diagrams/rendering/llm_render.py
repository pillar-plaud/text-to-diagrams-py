"""单张图的 LLM 渲染。

两层校验:
1. SVG 结构校验(`validate_svg`):XML 合法、根 <svg>、viewBox 存在。
2. 几何校验(`check_geometry`):rect 越界、同行重叠、4px 网格、焦点 ≤ 2。

任一层失败 → 把问题反馈给 LLM,重试 1 次。
两层都通过 → 直接返回(零额外成本,简单 case 走这条快路径)。
两次都失败 → 第一层失败抛 SvgValidationError;第二层失败仍返回 SVG(best-effort)。
"""

from __future__ import annotations

import logging
import re

from text_to_diagrams.exceptions import SvgValidationError
from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.models import DiagramSpec, TokenUsage
from text_to_diagrams.rendering.prompts import (
    build_renderer_system,
    build_renderer_user,
    extract_template_svg,
)
from text_to_diagrams.style.tokens import Style
from text_to_diagrams.validators.geometry import (
    check_geometry,
    format_geometry_feedback,
)
from text_to_diagrams.validators.svg_validator import extract_svg_block, validate_svg

logger = logging.getLogger(__name__)

_VIEWBOX_RE = re.compile(r'viewBox="([^"]+)"')


def _expected_viewbox(diagram_type: str) -> str | None:
    template_svg = extract_template_svg(diagram_type)
    m = _VIEWBOX_RE.search(template_svg)
    return m.group(1) if m else None


def _svg_feedback(issues: list[str]) -> str:
    return (
        "上次返回的 SVG 有以下问题,请修正并重新输出。"
        "**只输出 <svg>...</svg> 块,不要 markdown 围栏,不要任何前后文字。**\n"
        + "\n".join(f"- {x}" for x in issues)
    )


async def render_one(
    *,
    client: LLMClient,
    model: str,
    spec: DiagramSpec,
    style: Style,
) -> tuple[str, TokenUsage]:
    """渲染单张图,返回 SVG 字符串与 token 用量。"""
    system = build_renderer_system()
    user = build_renderer_user(spec, style)

    raw, usage = await client.text(
        model=model,
        system=system,
        user=user,
        temperature=0.4,
    )
    svg = extract_svg_block(raw)
    expected_vb = _expected_viewbox(spec.type.value)

    # ---------- 第 1 层:SVG 结构 ----------
    svg_report = validate_svg(svg or "", expected_viewbox=expected_vb)
    if not svg_report.valid:
        logger.warning("svg validation failed for %s: %s", spec.type.value, svg_report.issues)
        svg, usage = await _retry_with_feedback(
            client=client,
            model=model,
            system=system,
            user=user,
            usage=usage,
            feedback=_svg_feedback(svg_report.issues),
        )
        # 重试后必须有合法 SVG,否则抛
        report2 = validate_svg(svg or "", expected_viewbox=expected_vb)
        if not report2.valid:
            raise SvgValidationError(
                f"渲染 {spec.type.value} 失败,重试后 SVG 仍无效: {report2.issues}"
            )

    # ---------- 第 2 层:几何 ----------
    geom = check_geometry(
        svg or "",
        brand_color=style["brand"],
        brand_tint=style["brand-tint"],
    )
    if geom.is_clean:
        return svg, usage  # type: ignore[return-value]

    # 几何有问题,反馈重试一次
    logger.warning(
        "geometry issues for %s: %d issues (%s)",
        spec.type.value,
        len(geom.issues),
        ",".join({i.code for i in geom.issues}),
    )
    feedback = format_geometry_feedback(geom)
    svg_retry, usage = await _retry_with_feedback(
        client=client,
        model=model,
        system=system,
        user=user,
        usage=usage,
        feedback=feedback,
    )

    # 重试后再校验一次,作记录;但即使仍有问题也返回(best-effort)
    geom2 = check_geometry(
        svg_retry or "",
        brand_color=style["brand"],
        brand_tint=style["brand-tint"],
    )
    if not geom2.is_clean:
        logger.warning(
            "geometry issues remain after retry for %s: %d issues",
            spec.type.value,
            len(geom2.issues),
        )

    # 重试结果即使有几何问题也优于第一次的(LLM 至少看了反馈)
    return svg_retry or svg, usage  # type: ignore[return-value]


async def _retry_with_feedback(
    *,
    client: LLMClient,
    model: str,
    system: str,
    user: str,
    usage: TokenUsage,
    feedback: str,
) -> tuple[str | None, TokenUsage]:
    """带反馈重试一次。usage 累加到传入的 usage 对象。"""
    raw, retry_usage = await client.text(
        model=model,
        system=system,
        user=user + "\n\n# 上次的错误反馈\n\n" + feedback,
        temperature=0.2,
    )
    usage.add(retry_usage)
    return extract_svg_block(raw), usage
