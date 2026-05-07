"""顶层模板:文档骨架 + <style> + 顺序拼 block。

入口:render_summary(spec) -> str,返回完整 standalone HTML 文档。

页面顺序(注意力金字塔):
  page header → verdict → legend(若 roles 非空) → body grid → deferred → actions
"""

from __future__ import annotations

from text_to_diagrams.summary.models import (
    CausalChainBlock,
    ComparisonBlock,
    MetricsBlock,
    PipelineBlock,
    Role,
    SummarySpec,
    TimelineBlock,
    VerdictBlock,
)
from text_to_diagrams.summary.rendering._html import esc
from text_to_diagrams.summary.rendering.blocks.action_items import render_action_items
from text_to_diagrams.summary.rendering.blocks.causal_chain import render_causal_chain
from text_to_diagrams.summary.rendering.blocks.comparison import render_comparison
from text_to_diagrams.summary.rendering.blocks.deferred import render_deferred
from text_to_diagrams.summary.rendering.blocks.metrics import render_metrics
from text_to_diagrams.summary.rendering.blocks.pipeline import render_pipeline
from text_to_diagrams.summary.rendering.blocks.timeline import render_timeline
from text_to_diagrams.summary.rendering.blocks.verdict import render_verdict
from text_to_diagrams.summary.rendering.layout import grid_class
from text_to_diagrams.summary.tokens import (
    FONT_FAMILY,
    category_color,
    render_root_css,
)

# ---------- CSS:全部 token + 全部 block 样式硬编码在这里 ----------
# 维护守则:
# - 所有颜色只引用 var(--xxx),token 在 :root 里硬编码(由 tokens.py 生成)
# - 字号只用 var(--fs-...),阶梯固定 6 档
# - 不依赖宿主 CSS,离开任何环境都能打开
# - 不用 box-shadow / gradient / 3D / emoji(设计指南反模式)

_CSS_RESET_AND_BASE = """
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg-page);
    color: var(--text-primary);
    -webkit-font-smoothing: antialiased;
  }
  body {
    font-family: """ + FONT_FAMILY + """;
    font-size: var(--fs-body);
    line-height: 1.55;
  }
  .container {
    max-width: 1080px;
    margin: 0 auto;
    padding: 32px 24px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .page-title {
    font-size: var(--fs-page-title);
    font-weight: 500;
    margin: 0 0 4px;
    color: var(--text-primary);
    line-height: 1.3;
  }
  .page-subtitle {
    font-size: var(--fs-body);
    color: var(--text-secondary);
    margin: 0 0 16px;
  }
"""

_CSS_VERDICT = """
  .verdict {
    border-radius: 12px;
    padding: 16px 20px;
    display: flex;
    align-items: flex-start;
    gap: 16px;
  }
  .verdict-info { background: var(--info-bg); }
  .verdict-positive { background: var(--positive-bg); }
  .verdict-warning { background: var(--warning-bg); }
  .verdict-danger { background: var(--danger-bg); }
  .verdict-badge {
    color: #fff;
    font-size: var(--fs-label);
    font-weight: 500;
    padding: 4px 10px;
    border-radius: 999px;
    flex-shrink: 0;
    letter-spacing: 0.5px;
    margin-top: 1px;
  }
  .verdict-badge-info { background: var(--info-text); }
  .verdict-badge-positive { background: var(--positive-text); }
  .verdict-badge-warning { background: var(--warning-text); }
  .verdict-badge-danger { background: var(--danger-text); }
  .verdict-body { flex: 1; min-width: 0; }
  .verdict-title {
    font-size: var(--fs-block-title);
    font-weight: 500;
    line-height: 1.4;
  }
  .verdict-info .verdict-title { color: var(--info-text); }
  .verdict-positive .verdict-title { color: var(--positive-text); }
  .verdict-warning .verdict-title { color: var(--warning-text); }
  .verdict-danger .verdict-title { color: var(--danger-text); }
  .verdict-sub {
    font-size: var(--fs-body);
    margin-top: 4px;
    opacity: 0.8;
  }
  .verdict-info .verdict-sub { color: var(--info-text); }
  .verdict-positive .verdict-sub { color: var(--positive-text); }
  .verdict-warning .verdict-sub { color: var(--warning-text); }
  .verdict-danger .verdict-sub { color: var(--danger-text); }
"""

_CSS_LEGEND = """
  .legend {
    display: flex;
    gap: 14px;
    align-items: center;
    flex-wrap: wrap;
    font-size: var(--fs-small);
    color: var(--text-secondary);
    padding: 0 4px;
  }
  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .legend-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
  }
"""

_CSS_PANEL = """
  .panel {
    background: var(--bg-secondary);
    border-radius: 12px;
    padding: 16px;
  }
  .panel-label {
    font-size: var(--fs-label);
    font-weight: 500;
    color: var(--text-secondary);
    letter-spacing: 0.8px;
    text-transform: uppercase;
    margin-bottom: 10px;
  }
  .panel-title {
    font-size: var(--fs-card-title);
    font-weight: 500;
    margin-bottom: 12px;
    line-height: 1.4;
  }
  .panel-foot {
    margin-top: 12px;
    padding-top: 10px;
    border-top: 0.5px solid var(--border-tertiary);
    font-size: var(--fs-label);
    color: var(--text-secondary);
    line-height: 1.5;
  }
"""

_CSS_BODY_GRID = """
  .body-grid { display: grid; gap: 14px; }
  .body-grid-single { grid-template-columns: 1fr; }
  .body-grid-two {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr);
  }
  .body-grid .wide-block { grid-column: 1 / -1; }
  @media (max-width: 600px) {
    .body-grid-two { grid-template-columns: 1fr; }
  }
"""

_CSS_CHAIN = """
  .chain { display: flex; flex-direction: column; gap: 6px; }
  .chain-item {
    background: var(--bg-card);
    border: 0.5px solid var(--border-tertiary);
    border-radius: 6px;
    padding: 8px 10px;
    font-size: var(--fs-small);
    display: flex;
    align-items: flex-start;
    gap: 6px;
  }
  .chain-item-warn {
    background: var(--warning-bg);
    border: 0.5px solid var(--warning-border);
    color: var(--warning-text);
  }
  .chain-arrow {
    text-align: center;
    color: var(--text-tertiary);
    font-size: 14px;
    line-height: 1;
  }
  .chain-num {
    color: var(--text-tertiary);
    flex-shrink: 0;
  }
"""

_CSS_OPTIONS = """
  .options {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 10px;
  }
  .option {
    background: var(--bg-card);
    border: 0.5px solid var(--border-tertiary);
    border-radius: 8px;
    padding: 12px;
    position: relative;
  }
  .option-dim { opacity: 0.65; }
  .option-win { border: 2px solid var(--danger-border); }
  .win-badge {
    position: absolute;
    top: -10px;
    right: 8px;
    background: var(--danger-border);
    color: #fff;
    font-size: 10px;
    font-weight: 500;
    padding: 2px 8px;
    border-radius: 999px;
    letter-spacing: 0.5px;
  }
  .option-tag {
    font-size: var(--fs-label);
    color: var(--text-tertiary);
    margin-bottom: 4px;
  }
  .option-name {
    font-size: var(--fs-body);
    font-weight: 500;
    margin-bottom: 8px;
  }
  .option-name-win { color: var(--danger-text); }
  .option-name-dim { color: var(--text-secondary); }
  .option-desc {
    font-size: var(--fs-label);
    color: var(--text-secondary);
    line-height: 1.5;
  }
  .info-note {
    margin-top: 12px;
    padding: 8px 10px;
    background: var(--info-bg);
    border-radius: 6px;
    font-size: var(--fs-label);
    color: var(--info-text);
    line-height: 1.5;
  }
  .info-note strong { font-weight: 500; }
"""

_CSS_PIPELINE = """
  .pipeline {
    display: flex;
    align-items: stretch;
    gap: 0;
    flex-wrap: nowrap;
  }
  .role-card {
    flex: 1 1 0;
    border-radius: 0 8px 8px 0;
    padding: 10px 12px;
    position: relative;
    min-width: 0;
  }
  .role-name {
    font-size: var(--fs-label);
    margin-bottom: 2px;
  }
  .role-action {
    font-size: var(--fs-body);
    font-weight: 500;
  }
  .role-note {
    font-size: var(--fs-label);
    margin-top: 2px;
  }
  .pipeline-arrow {
    flex: 0 0 24px;
    text-align: center;
    color: var(--text-tertiary);
    font-size: 16px;
    align-self: center;
  }
  .block-badge {
    position: absolute;
    top: -8px;
    right: 8px;
    background: var(--warning-bg);
    color: var(--warning-text);
    font-size: 10px;
    font-weight: 500;
    padding: 2px 6px;
    border-radius: 4px;
    border: 0.5px solid var(--warning-border);
  }
  @media (max-width: 600px) {
    .pipeline { flex-direction: column; }
    .role-card { border-radius: 8px; }
    .pipeline-arrow { transform: rotate(90deg); }
  }
"""

_CSS_TIMELINE = """
  .timeline {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 14px;
    position: relative;
    padding-top: 14px;
  }
  .timeline-phase {
    position: relative;
    padding-top: 18px;
    border-top: 1px solid var(--border-tertiary);
  }
  .timeline-phase-focal { border-top: 2px solid var(--info-border); }
  .timeline-dot {
    position: absolute;
    top: -6px;
    left: 0;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--text-tertiary);
  }
  .timeline-phase-focal .timeline-dot { background: var(--info-border); }
  .timeline-date {
    font-size: var(--fs-label);
    color: var(--text-tertiary);
    letter-spacing: 0.5px;
    margin-bottom: 2px;
  }
  .timeline-label {
    font-size: var(--fs-body);
    font-weight: 500;
    line-height: 1.4;
  }
  .timeline-detail {
    font-size: var(--fs-label);
    color: var(--text-secondary);
    margin-top: 4px;
    line-height: 1.5;
  }
"""

_CSS_METRICS = """
  .metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 10px;
  }
  .metric-item {
    background: var(--bg-card);
    border: 0.5px solid var(--border-tertiary);
    border-radius: 8px;
    padding: 10px 12px;
  }
  .metric-label {
    font-size: var(--fs-label);
    color: var(--text-tertiary);
    margin-bottom: 4px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  .metric-value {
    font-size: 18px;
    font-weight: 500;
    line-height: 1.3;
  }
  .metric-value-positive { color: var(--positive-text); }
  .metric-value-warning { color: var(--warning-text); }
  .metric-value-danger { color: var(--danger-text); }
  .metric-value-neutral { color: var(--text-primary); }
  .metric-sub {
    font-size: var(--fs-label);
    color: var(--text-secondary);
    margin-top: 2px;
  }
"""

_CSS_DEFERRED = """
  .deferred {
    border: 0.5px dashed var(--border-secondary);
    border-radius: 12px;
    padding: 12px 16px;
    opacity: 0.85;
  }
  .deferred-head {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .deferred-tag {
    background: var(--bg-secondary);
    color: var(--text-tertiary);
    font-size: 10px;
    font-weight: 500;
    padding: 3px 8px;
    border-radius: 4px;
    letter-spacing: 0.5px;
  }
  .deferred-title {
    font-size: var(--fs-body);
    font-weight: 500;
    color: var(--text-secondary);
  }
  .deferred-body {
    font-size: var(--fs-small);
    color: var(--text-tertiary);
    line-height: 1.6;
    margin-top: 6px;
  }
"""

_CSS_ACTIONS = """
  .actions {
    background: var(--bg-card);
    border: 0.5px solid var(--border-tertiary);
    border-radius: 12px;
    padding: 16px;
  }
  .actions-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px;
  }
  .owner-block { padding-top: 10px; }
  .owner-name {
    font-size: var(--fs-small);
    font-weight: 500;
    margin-bottom: 8px;
  }
  .todo-list { display: flex; flex-direction: column; gap: 8px; }
  .todo-item {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    font-size: var(--fs-small);
    line-height: 1.5;
  }
  .todo-box { color: var(--text-tertiary); flex-shrink: 0; }
  .todo-deadline { color: var(--text-tertiary); font-size: var(--fs-label); }
"""


def _build_full_css() -> str:
    root_css = render_root_css()
    return (
        ":root {\n" + root_css + "\n  }\n"
        + _CSS_RESET_AND_BASE
        + _CSS_VERDICT
        + _CSS_LEGEND
        + _CSS_PANEL
        + _CSS_BODY_GRID
        + _CSS_CHAIN
        + _CSS_OPTIONS
        + _CSS_PIPELINE
        + _CSS_TIMELINE
        + _CSS_METRICS
        + _CSS_DEFERRED
        + _CSS_ACTIONS
    )


def _render_legend(roles: list[Role]) -> str:
    if not roles:
        return ""
    items: list[str] = []
    for r in roles:
        border = category_color(r.color_id, "border")
        items.append(
            '<span class="legend-item">'
            f'<span class="legend-dot" style="background: {border};"></span>'
            f"{esc(r.name)}"
            "</span>"
        )
    return '<div class="legend">' + "".join(items) + "</div>"


def _render_body_block(block, roles: dict[str, Role]) -> str:  # noqa: ANN001
    """根据 block 类型分发到对应 renderer。"""
    if isinstance(block, CausalChainBlock):
        return render_causal_chain(block)
    if isinstance(block, ComparisonBlock):
        return render_comparison(block)
    if isinstance(block, PipelineBlock):
        return render_pipeline(block, roles)
    if isinstance(block, TimelineBlock):
        return render_timeline(block)
    if isinstance(block, MetricsBlock):
        return render_metrics(block)
    raise TypeError(f"未知的 BodyBlock 类型: {type(block).__name__}")


def render_summary(spec: SummarySpec) -> str:
    """渲染完整 standalone HTML 文档。

    spec.verdict 必须非 None;调用方负责在 verdict=None 时跳过(不调本函数)。
    """
    if spec.verdict is None:
        # 防御性兜底:理论上 pipeline 在 verdict=None 时已降级,不会进到 renderer
        raise ValueError("render_summary 要求 spec.verdict 非空;无 verdict 时管线层应跳过总结图")

    role_map: dict[str, Role] = {r.id: r for r in spec.roles}

    # 1. 文档头
    parts: list[str] = []
    parts.append('<!DOCTYPE html>')
    parts.append('<html lang="zh-CN">')
    parts.append("<head>")
    parts.append('<meta charset="UTF-8">')
    parts.append(
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    )
    parts.append(f"<title>{esc(spec.page_title)}</title>")
    parts.append("<style>")
    parts.append(_build_full_css())
    parts.append("</style>")
    parts.append("</head>")
    parts.append('<body>')
    parts.append('<div class="container">')

    # 2. 页头 + verdict
    parts.append(f'<h1 class="page-title">{esc(spec.page_title)}</h1>')
    if spec.page_subtitle:
        parts.append(f'<p class="page-subtitle">{esc(spec.page_subtitle)}</p>')

    parts.append(render_verdict(spec.verdict))

    # 3. legend(若有 roles)
    legend_html = _render_legend(spec.roles)
    if legend_html:
        parts.append(legend_html)

    # 4. body grid
    if spec.body:
        body_cls = grid_class(spec.body)
        parts.append(f'<div class="body-grid {body_cls}">')
        for block in spec.body:
            parts.append(_render_body_block(block, role_map))
        parts.append("</div>")

    # 5. deferred
    for d in spec.deferred:
        parts.append(render_deferred(d))

    # 6. action items
    if spec.actions is not None:
        parts.append(render_action_items(spec.actions, role_map))

    parts.append("</div>")  # .container
    parts.append("</body>")
    parts.append("</html>")

    return "\n".join(parts)


# 防御性导入,让外部按 `from text_to_diagrams.summary.rendering.document import VerdictBlock` 也能拿到
__all__ = ["render_summary", "VerdictBlock"]
