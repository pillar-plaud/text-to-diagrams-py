"""公开 API:generate_summary (async) + generate_summary_sync (sync wrapper)。

与 generate_diagrams 严格对齐参数风格(关键字参数、output_dir / output_basename、
config / Style 缺省、env 取凭证),让两条管线对调用方而言"长得一样"。
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from text_to_diagrams.summary.models import SummaryConfig, SummaryResult
from text_to_diagrams.summary.pipeline import run_summary_pipeline


async def generate_summary(
    *,
    text: str,
    output_dir: str | Path | None = None,
    output_basename: str = "output",
    config: SummaryConfig | None = None,
) -> SummaryResult:
    """从源文本生成 standalone HTML 总结图。

    参数:
        text: markdown 源文。
        output_dir: 输出目录;None 表示不写盘,只在 result.html_content 里返回。
        output_basename: 输出文件名前缀,写盘文件为 <basename>-summary.html。
        config: SummaryConfig,缺省取默认值。

    LLM 凭证从环境变量读:`OPENAI_API_KEY` / `OPENAI_BASE_URL`。

    返回:SummaryResult。
    - skipped=True 表示文本不适合做总结图(无 verdict),html_content 为空字符串,
      调用方应降级处理(如 web 端切回 17 种图模式)。
    """
    cfg = config or SummaryConfig()
    out_dir = Path(output_dir) if output_dir is not None else None

    return await run_summary_pipeline(
        text=text,
        output_dir=out_dir,
        output_basename=output_basename,
        config=cfg,
    )


def generate_summary_sync(
    *,
    text: str,
    output_dir: str | Path | None = None,
    output_basename: str = "output",
    config: SummaryConfig | None = None,
) -> SummaryResult:
    """同步包装。在已有 event loop 时禁用(显式提示用户用 async 版本)。"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "已存在运行中的 event loop,请直接 await generate_summary(...) 而非用 _sync 版本。"
        )

    return asyncio.run(
        generate_summary(
            text=text,
            output_dir=output_dir,
            output_basename=output_basename,
            config=config,
        )
    )
