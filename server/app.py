"""FastAPI Web 服务:两栏页面 + /api/generate。

包装现有 `generate_diagrams` 库:
- 不写盘(output_dir=None),SVG 内联到返回的 markdown 里
- 仅 LLM 凭证(OPENAI_API_KEY / OPENAI_BASE_URL)从环境变量读
- 其他参数(模型、并发、超时、字符上限等)在本文件内以常量定义
- 静态文件由同一个进程托管,无需挂 nginx
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def _load_dotenv_if_present() -> None:
    """启动时把 repo 根的 .env 读进 os.environ,**.env 胜过 shell env**。

    设计取舍(逆 python-dotenv 默认):该项目的 `.env` 是项目级事实源,
    应当压过用户 shell 里残留的同名变量(典型场景:多个项目各自一把 LLM key,
    本机 ~/.zshrc 里 export 了 OpenAI 直连 key,本项目 .env 配的是 LiteLLM 代理 key)。

    docker-compose 会自动加载 .env,但裸 uvicorn / `uv run uvicorn` 不会;
    这里手动跑一遍让本地 / 容器行为一致。

    解析规则极简:
    - 跳过空行 / `#` 开头注释
    - 形式 `KEY=VALUE`
    - 两端引号(单或双)被剥掉
    - 项目的 .env 覆盖 shell 已有同名变量

    需要临时拿 shell 里的 key 跑一次时,把对应行从 `.env` 里删掉即可。
    """
    candidate = Path(__file__).resolve().parent.parent / ".env"
    if not candidate.exists():
        return
    try:
        loaded: list[str] = []
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if (value.startswith('"') and value.endswith('"')) or (
                value.startswith("'") and value.endswith("'")
            ):
                value = value[1:-1]
            if not key:
                continue
            os.environ[key] = value  # .env wins over shell
            loaded.append(key)
        if loaded:
            logger.info("loaded .env: %s", ", ".join(loaded))
    except OSError as exc:
        logger.warning("读取 .env 失败,忽略: %s", exc)


# 在 import 任何会读 env 的依赖(包括 OpenAI SDK)之前先加载
_load_dotenv_if_present()


import asyncio  # noqa: E402

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from text_to_diagrams import (  # noqa: E402
    GenerationConfig,
    SummaryConfig,
    generate_diagrams,
    generate_summary,
)
from text_to_diagrams.exceptions import PlanningError, TextToDiagramsError  # noqa: E402
from text_to_diagrams.models import RenderError  # noqa: E402
from text_to_diagrams.summary.exceptions import SummaryPlanningError  # noqa: E402
from text_to_diagrams.summary.models import SummaryMode  # noqa: E402
from text_to_diagrams.web_inline import inline_svgs_into_markdown  # noqa: E402

# ------------------------ 配置(代码常量,要改请直接编辑这里)------------------------

# LLM 模型名(用于 7 种 LLM 类型 renderer:architecture / flowchart / sequence / er /
# state-machine / venn / quadrant)。这条 path 是 N 次并发调用 + token 大头,优先选 flash。
# 选 gemini-3-flash-preview 而非 -lite:lite 在 SVG 改写(text/rect 微调)上常欠火候。
LLM_MODEL = "gemini-3-flash-preview"

# planner 用的模型(整次调用 1 次,产出 Plan 结构化 JSON)。
# 选 gpt-5.5(reasoning 模型,内部 reasoning_tokens 思考)而非 flash:
# planner 要输出深嵌套 schema(TreeContent / SwimlaneContent / BarChartContent 等),
# flash 实测会产 {} 或 [null, null, ...] 这类幻觉;reasoning 模型在 structured output 上极稳。
# 代价:planner 单次调用慢一些(~10~30s),但只 1 次,renderer 那 N 次仍走 flash 不受影响。
PLANNER_MODEL = "gpt-5.5"

# LLM 路径并发上限(asyncio.Semaphore)
MAX_CONCURRENCY = 8

# 单次 LLM 调用超时(秒)。整张图集生成总耗时受其约束。
REQUEST_TIMEOUT = 300.0  # 5 min

# 单次请求 markdown 输入字符上限,防止误粘超长文本
MAX_INPUT_CHARS = 60000

# 监听地址 / 端口(uvicorn 启动时被 CMD 显式覆盖,这里仅作记录)
LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 8000

# 静态资源目录
STATIC_DIR = Path(__file__).resolve().parent / "static"

# ----------------------------------------------------------------------------


class GenerateRequest(BaseModel):
    text: str = Field(..., description="markdown 源文本")
    mode: SummaryMode = Field(
        default=SummaryMode.diagrams,
        description="diagrams=分点配图(默认,与原行为兼容)/ summary=只生成总结图 / both=两者并发",
    )


class DiagramSummary(BaseModel):
    figure_idx: int
    type: str
    title: str
    caption: str
    anchor_kind: str
    anchor_target: str | None


class PlanSummary(BaseModel):
    page_title: str
    rationale: str
    diagrams: list[DiagramSummary]


class UsageSummary(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    cached_prompt_tokens: int
    total_tokens: int


class GenerateResponse(BaseModel):
    """统一返回结构。三种 mode 下不同字段会被填充:

    - diagrams: markdown / plan / errors 有值,summary_html / summary_skipped 为 null/false
    - summary:  summary_html / summary_skipped 有值,markdown 为空,plan/diagrams 为 null
    - both:     都有值
    """

    mode: SummaryMode
    markdown: str = Field(default="", description="带内联 <svg> 的最终 markdown(diagrams/both 模式)")
    plan: PlanSummary | None = None
    errors: list[RenderError] = Field(default_factory=list)
    summary_html: str = Field(default="", description="standalone HTML 总结图(summary/both 模式)")
    summary_skipped: bool = Field(default=False, description="LLM 判断文本不适合做总结图")
    summary_skip_reason: str | None = None
    usage: UsageSummary
    duration_seconds: float


# ------------------------ App ------------------------

app = FastAPI(
    title="text-to-diagrams",
    version="0.0.1",
    description="Markdown 文本输入,自动生成图表并内联到 markdown 返回。",
)

# 设计上前后端同源(uvicorn 一并托管 /static),不开 CORS。
# 真要跨域,自行 import CORSMiddleware 加 allowlist。


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def _run_diagrams(text: str):
    """跑分点配图管线,返回 (markdown_inline, plan_summary, errors, usage, duration)。
    任何异常向上抛(由调用方统一映射 HTTP 状态)。"""
    result = await generate_diagrams(
        text=text,
        output_dir=None,
        output_basename="figure",
        config=GenerationConfig(
            model=LLM_MODEL,
            planner_model=PLANNER_MODEL,
            max_concurrency=MAX_CONCURRENCY,
            request_timeout=REQUEST_TIMEOUT,
        ),
    )
    markdown_inline = inline_svgs_into_markdown(
        markdown=result.markdown_content,
        svgs=result.svgs,
        errors=result.errors,
    )
    plan_summary = PlanSummary(
        page_title=result.plan.page_title,
        rationale=result.plan.rationale,
        diagrams=[
            DiagramSummary(
                figure_idx=i + 1,
                type=d.type.value,
                title=d.title,
                caption=d.caption,
                anchor_kind=d.anchor.kind.value,
                anchor_target=d.anchor.section_id or d.anchor.paragraph_id,
            )
            for i, d in enumerate(result.plan.diagrams)
        ],
    )
    return markdown_inline, plan_summary, result.errors, result.usage, result.duration_seconds


async def _run_summary(text: str):
    """跑总结图管线,返回 (html, skipped, skip_reason, usage, duration)。"""
    result = await generate_summary(
        text=text,
        output_dir=None,
        output_basename="output",
        config=SummaryConfig(
            model=PLANNER_MODEL,  # 总结图也是 reasoning 任务,共用 planner 模型更稳
            request_timeout=REQUEST_TIMEOUT,
        ),
    )
    return (
        result.html_content,
        result.skipped,
        result.skip_reason,
        result.usage,
        result.duration_seconds,
    )


@app.post("/api/generate", response_model=GenerateResponse)
async def generate(req: GenerateRequest) -> GenerateResponse:
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text 不能为空")
    if len(text) > MAX_INPUT_CHARS:
        raise HTTPException(
            status_code=413,
            detail=f"text 过长({len(text)} > {MAX_INPUT_CHARS}),请缩短输入",
        )

    if not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(
            status_code=503,
            detail="服务端未配置 OPENAI_API_KEY,无法调用 LLM",
        )

    mode = req.mode

    # 默认值,three-mode 下分别填充
    markdown_inline = ""
    plan_summary: PlanSummary | None = None
    errors: list[RenderError] = []
    summary_html = ""
    summary_skipped = False
    summary_skip_reason: str | None = None
    total_prompt = total_completion = total_cached = 0
    duration = 0.0

    try:
        if mode == SummaryMode.diagrams:
            (
                markdown_inline,
                plan_summary,
                errors,
                usage,
                duration,
            ) = await _run_diagrams(text)
            total_prompt = usage.prompt_tokens
            total_completion = usage.completion_tokens
            total_cached = usage.cached_prompt_tokens

        elif mode == SummaryMode.summary:
            (
                summary_html,
                summary_skipped,
                summary_skip_reason,
                usage,
                duration,
            ) = await _run_summary(text)
            total_prompt = usage.prompt_tokens
            total_completion = usage.completion_tokens
            total_cached = usage.cached_prompt_tokens

        elif mode == SummaryMode.both:
            # 并发两条管线;任一失败 → 整请求失败(简单语义,后续可改成 partial)
            diagrams_task = asyncio.create_task(_run_diagrams(text))
            summary_task = asyncio.create_task(_run_summary(text))
            (
                (markdown_inline, plan_summary, errors, d_usage, d_dur),
                (summary_html, summary_skipped, summary_skip_reason, s_usage, s_dur),
            ) = await asyncio.gather(diagrams_task, summary_task)
            total_prompt = d_usage.prompt_tokens + s_usage.prompt_tokens
            total_completion = d_usage.completion_tokens + s_usage.completion_tokens
            total_cached = d_usage.cached_prompt_tokens + s_usage.cached_prompt_tokens
            duration = max(d_dur, s_dur)  # 并发,取长板

    except SummaryPlanningError as e:
        logger.exception("summary planning failed")
        raise HTTPException(status_code=502, detail=f"SummaryPlanningError: {e}") from e
    except PlanningError as e:
        logger.exception("planning failed (mode=%s)", mode.value)
        raise HTTPException(status_code=502, detail=f"PlanningError: {e}") from e
    except TextToDiagramsError as e:
        logger.exception("pipeline failed")
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}") from e
    except Exception as e:  # noqa: BLE001
        logger.exception("unexpected failure")
        raise HTTPException(status_code=500, detail=f"unexpected: {e}") from e

    return GenerateResponse(
        mode=mode,
        markdown=markdown_inline,
        plan=plan_summary,
        errors=errors,
        summary_html=summary_html,
        summary_skipped=summary_skipped,
        summary_skip_reason=summary_skip_reason,
        usage=UsageSummary(
            prompt_tokens=total_prompt,
            completion_tokens=total_completion,
            cached_prompt_tokens=total_cached,
            total_tokens=total_prompt + total_completion,
        ),
        duration_seconds=duration,
    )


# ------------------------ 静态资源 ------------------------
# 注:StaticFiles 不会处理根路径 "/",所以 index 单独走 FileResponse。

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")
else:
    logger.warning("static dir not found: %s", STATIC_DIR)
