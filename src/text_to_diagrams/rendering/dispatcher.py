"""并发分发:对 plan.diagrams 并行渲染,native 优先,LLM 兜底。

对 native 类型(10 种):同步执行(纯 CPU,毫秒级),用 asyncio.to_thread 不阻塞。
对 LLM 类型(7 种):走原 LLM 渲染路径,带 Semaphore 限流。
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

from pydantic import ValidationError

from text_to_diagrams.exceptions import RenderingError
from text_to_diagrams.llm.client import LLMClient
from text_to_diagrams.models import DiagramSpec, Plan, RenderOutput, TokenUsage
from text_to_diagrams.rendering.llm_render import render_one as llm_render_one
from text_to_diagrams.rendering.native import NATIVE_RENDERERS, is_native
from text_to_diagrams.style.tokens import Style

logger = logging.getLogger(__name__)


def _render_native_sync(spec: DiagramSpec, style: Style) -> str:
    """同步执行 native 渲染。校验 content schema → 调 render → 返回 SVG。"""
    render_fn, schema_cls = NATIVE_RENDERERS[spec.type.value]
    try:
        # 校验 content 形状(让 ValidationError 早爆,带清晰信息)
        schema_cls.model_validate(spec.content)
    except ValidationError as e:
        raise RenderingError(
            f"native renderer {spec.type.value} 的 content schema 校验失败:{e}"
        ) from e
    return render_fn(spec, style)


async def render_all(
    *,
    client: LLMClient,
    model: str,
    plan: Plan,
    style: Style,
    max_concurrency: int = 8,
    on_progress: Callable[[str], None] | None = None,
) -> tuple[list[RenderOutput], TokenUsage]:
    sem = asyncio.Semaphore(max_concurrency)
    total_usage = TokenUsage()
    usage_lock = asyncio.Lock()

    async def _emit(msg: str) -> None:
        if on_progress is None:
            return
        try:
            on_progress(msg)
        except Exception:  # noqa: BLE001
            logger.exception("on_progress callback failed")

    async def _one(idx: int, spec: DiagramSpec) -> RenderOutput:
        t0 = time.monotonic()
        type_str = spec.type.value
        backend = "native" if is_native(type_str) else "llm"
        await _emit(f"render start  #{idx} [{backend:<6}]: {type_str} — {spec.title}")
        try:
            if is_native(type_str):
                # native:CPU bound,放线程池避免阻塞 event loop
                svg = await asyncio.to_thread(_render_native_sync, spec, style)
            else:
                async with sem:
                    svg, usage = await llm_render_one(
                        client=client, model=model, spec=spec, style=style
                    )
                    async with usage_lock:
                        total_usage.add(usage)
            dt = time.monotonic() - t0
            await _emit(f"render done   #{idx} [{backend:<6}]: {type_str} ({dt:.1f}s)")
            return RenderOutput(figure_idx=idx, spec=spec, svg=svg, error=None)
        except Exception as e:  # noqa: BLE001
            dt = time.monotonic() - t0
            msg = f"{type(e).__name__}: {e}"
            await _emit(f"render FAIL   #{idx} [{backend:<6}]: {type_str} ({dt:.1f}s) — {msg}")
            logger.exception("render %d (%s) failed", idx, type_str)
            return RenderOutput(figure_idx=idx, spec=spec, svg=None, error=msg)

    tasks = [_one(i, spec) for i, spec in enumerate(plan.diagrams, 1)]
    outputs = await asyncio.gather(*tasks)
    return outputs, total_usage
