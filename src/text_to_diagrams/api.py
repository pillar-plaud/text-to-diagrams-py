"""公开 API:generate_diagrams (async) + generate_diagrams_sync (sync wrapper)。"""

from __future__ import annotations

import asyncio
from pathlib import Path

from text_to_diagrams.models import GenerationConfig, GenerationResult
from text_to_diagrams.pipeline import run_pipeline
from text_to_diagrams.style.tokens import Style


async def generate_diagrams(
    *,
    text: str,
    output_dir: str | Path | None = None,
    output_basename: str = "output",
    config: GenerationConfig | None = None,
    style: Style | None = None,
) -> GenerationResult:
    """端到端调用。

    参数:
        text: markdown 源文。
        output_dir: 输出目录;None 表示不写盘,只在 result 里返回 markdown_content 与 svgs。
        output_basename: 输出文件名前缀。写盘时生成 <basename>.md + <basename>/figure-N-*.svg。
            markdown 里的 ![](路径) 也用 <basename>/figure-N-*.svg 这个相对路径。
        config: GenerationConfig,缺省取默认值。
        style: 颜色 / 字体方案,缺省 Style.default()。

    LLM 凭证从环境变量读:`OPENAI_API_KEY` / `OPENAI_BASE_URL`。
    """
    cfg = config or GenerationConfig()
    sty = style or Style.default()
    out_dir = Path(output_dir) if output_dir is not None else None

    return await run_pipeline(
        text=text,
        output_dir=out_dir,
        output_basename=output_basename,
        config=cfg,
        style=sty,
    )


def generate_diagrams_sync(
    *,
    text: str,
    output_dir: str | Path | None = None,
    output_basename: str = "output",
    config: GenerationConfig | None = None,
    style: Style | None = None,
) -> GenerationResult:
    """同步包装。在已有 event loop 时禁用(显式提示用户用 async 版本)。"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "已存在运行中的 event loop,请直接 await generate_diagrams(...) 而非用 _sync 版本。"
        )

    return asyncio.run(
        generate_diagrams(
            text=text,
            output_dir=output_dir,
            output_basename=output_basename,
            config=config,
            style=style,
        )
    )
