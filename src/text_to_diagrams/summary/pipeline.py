"""总结图端到端 pipeline:planner → renderer → 写盘。

不像 17 种图的管线那样需要 outline / 锚点 / 并发 —— 永远 1 张图,1 次 LLM 调用,
纯 Python 渲染,流程极简。
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.summary.models import SummaryConfig, SummaryResult
from text_to_diagrams.summary.planning.planner import plan_summary
from text_to_diagrams.summary.rendering.document import render_summary

logger = logging.getLogger(__name__)


def _emit(cfg: SummaryConfig, msg: str) -> None:
    if cfg.on_progress:
        try:
            cfg.on_progress(msg)
        except Exception:  # noqa: BLE001
            logger.exception("on_progress failed")


async def run_summary_pipeline(
    *,
    text: str,
    output_dir: Path | None,
    output_basename: str,
    config: SummaryConfig,
) -> SummaryResult:
    t0 = time.monotonic()

    client = LLMClient(
        timeout=config.request_timeout,
        max_retries=config.max_retries,
    )

    try:
        # 1. 规划:1 次 LLM 调用
        _emit(config, "summary planner: calling LLM")
        spec, usage = await plan_summary(
            client=client,
            model=config.model,
            source_text=text,
        )
        _emit(
            config,
            f"summary planner: spec extracted ({usage.total_tokens} tok)",
        )

        # 2. 没 verdict 直接降级
        if spec.verdict is None:
            _emit(config, "summary: skipped (no verdict in source text)")
            return SummaryResult(
                spec=spec,
                html_content="",
                html_path=None,
                skipped=True,
                skip_reason="文本不含明确结论判断,不适合总结图",
                usage=usage,
                duration_seconds=time.monotonic() - t0,
            )

        # 3. 渲染:纯 Python
        _emit(config, "summary renderer: assembling HTML")
        html = render_summary(spec)

        # 4. 写盘
        html_path: Path | None = None
        if output_dir is not None:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            html_path = output_dir / f"{output_basename}-summary.html"
            html_path.write_text(html, encoding="utf-8")
            _emit(config, f"summary: wrote {html_path}")

        return SummaryResult(
            spec=spec,
            html_content=html,
            html_path=html_path,
            skipped=False,
            skip_reason=None,
            usage=usage,
            duration_seconds=time.monotonic() - t0,
        )

    finally:
        await client.aclose()
