"""端到端 pipeline:解析 → 规划 → 并发渲染 → 组装 markdown → 写盘。"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from text_to_diagrams.assembly.markdown_doc import assemble_markdown
from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.markdown.outline import parse_outline
from text_to_diagrams.models import (
    GenerationConfig,
    GenerationResult,
    RenderError,
)
from text_to_diagrams.planning.planner import plan_diagrams
from text_to_diagrams.rendering.dispatcher import render_all
from text_to_diagrams.style.tokens import Style

logger = logging.getLogger(__name__)


def _emit(cfg: GenerationConfig, msg: str) -> None:
    if cfg.on_progress:
        try:
            cfg.on_progress(msg)
        except Exception:  # noqa: BLE001
            logger.exception("on_progress failed")


def _figure_filename(idx: int, dtype: str) -> str:
    return f"figure-{idx}-{dtype}.svg"


async def run_pipeline(
    *,
    text: str,
    output_dir: Path | None,
    output_basename: str,
    config: GenerationConfig,
    style: Style,
) -> GenerationResult:
    t0 = time.monotonic()

    client = LLMClient(
        timeout=config.request_timeout,
        max_retries=config.max_retries,
    )

    try:
        # 1. 解析
        _emit(config, "outline: parsing markdown")
        outline = parse_outline(text)
        _emit(
            config,
            f"outline: {len(outline.headings)} headings, {len(outline.paragraphs)} paragraphs",
        )

        # 2. 规划
        _emit(config, "planner: calling LLM")
        plan, plan_usage = await plan_diagrams(
            client=client,
            model=config.planner_model or config.model,
            source_text=text,
            outline=outline,
            style=style,
        )
        _emit(
            config,
            f"planner: {len(plan.diagrams)} diagrams planned ({plan_usage.total_tokens} tok)",
        )

        # 3. 并发渲染
        _emit(
            config,
            f"renderer: {len(plan.diagrams)} diagrams, max_concurrency={config.max_concurrency}",
        )
        outputs, render_usage = await render_all(
            client=client,
            model=config.model,
            plan=plan,
            style=style,
            max_concurrency=config.max_concurrency,
            on_progress=config.on_progress,
        )

        # 4. 决定每张图的相对引用路径(用于 markdown 里的 ![](...))
        figures_subdir = output_basename  # 输出目录下的子目录
        figure_paths: list[str | None] = []
        for o in outputs:
            if o.ok:
                figure_paths.append(
                    f"{figures_subdir}/{_figure_filename(o.figure_idx, o.spec.type.value)}"
                )
            else:
                figure_paths.append(None)

        # 5. 组装 markdown(原文 + 锚点插入)
        _emit(config, "assembly: markdown with anchor insertion")
        markdown_content = assemble_markdown(
            source_text=text,
            outline=outline,
            plan=plan,
            outputs=outputs,
            figure_paths=figure_paths,
        )

        # 6. 写盘(若指定了 output_dir)
        markdown_path: Path | None = None
        svg_paths: list[Path] = []

        if output_dir is not None:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            markdown_path = output_dir / f"{output_basename}.md"
            markdown_path.write_text(markdown_content, encoding="utf-8")

            figs_dir = output_dir / figures_subdir
            figs_dir.mkdir(parents=True, exist_ok=True)
            for o in outputs:
                if not o.ok:
                    continue
                p = figs_dir / _figure_filename(o.figure_idx, o.spec.type.value)
                p.write_text(o.svg or "", encoding="utf-8")
                svg_paths.append(p)

        # 7. 错误聚合
        errors = [
            RenderError(
                figure_idx=o.figure_idx,
                diagram_type=o.spec.type.value,
                error=o.error or "unknown",
            )
            for o in outputs
            if not o.ok
        ]

        # 8. usage 聚合
        total_usage = plan_usage
        total_usage.add(render_usage)

        return GenerationResult(
            plan=plan,
            markdown_path=markdown_path,
            svg_paths=svg_paths,
            markdown_content=markdown_content,
            svgs=[o.svg or "" for o in outputs],
            errors=errors,
            usage=total_usage,
            duration_seconds=time.monotonic() - t0,
        )

    finally:
        await client.aclose()
