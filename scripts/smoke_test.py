"""端到端 smoke test。读取 examples/case1.md,跑完整 pipeline,把产物写到 out/。

用法:
    python scripts/smoke_test.py
    python scripts/smoke_test.py path/to/your.md

脚本启动时会把 key/base_url 写入 OPENAI_API_KEY / OPENAI_BASE_URL env(仅当 env 未设置时),
所以无需手动 export。
⚠️ 该 key 是 demo 用的 LiteLLM 代理 key;若要把本仓库推到公开远端,先把它从源码里抹掉。
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

# 让脚本能直接 python scripts/smoke_test.py 运行,不依赖 pip install
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# ---------- LLM 凭证(demo 阶段,直接硬编码到 env)----------
os.environ.setdefault("OPENAI_BASE_URL", "https://litellm-staging-global.nicebuild.click/v1/")
os.environ.setdefault("OPENAI_API_KEY", "sk-PR1vWPRO6DCninAD31D5DbBb4105478e8aA65581F9E221D6")
LLM_MODEL = "claude-opus-4-6"   # 该 LiteLLM 代理用带版本号的命名;裸 "gpt-4o" 会 400
# -----------------------------------------------------------

from text_to_diagrams import GenerationConfig, generate_diagrams  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


async def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    src_path = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else repo_root / "examples" / "case1.md"
    )

    if not src_path.exists():
        print(f"输入文件不存在: {src_path}", file=sys.stderr)
        return 1

    text = src_path.read_text(encoding="utf-8")
    output_dir = repo_root / "out"
    basename = src_path.stem

    def progress(msg: str) -> None:
        print(f"  · {msg}")

    print(f"input:      {src_path}")
    print(f"output_dir: {output_dir}")
    print(f"basename:   {basename}")
    print("---")

    result = await generate_diagrams(
        text=text,
        output_dir=output_dir,
        output_basename=basename,
        config=GenerationConfig(
            model=LLM_MODEL,
            max_concurrency=8,
            on_progress=progress,
        ),
    )

    print("---")
    print(f"diagrams planned: {len(result.plan.diagrams)}")
    for i, d in enumerate(result.plan.diagrams, 1):
        a = d.anchor
        loc = (
            a.section_id
            or a.paragraph_id
            or "<append>"
        )
        print(f"  #{i:>2} {d.type.value:<14} anchor={a.kind.value:<18} → {loc}  | {d.title}")

    if result.errors:
        print(f"\nerrors ({len(result.errors)}):")
        for e in result.errors:
            print(f"  #{e.figure_idx} {e.diagram_type}: {e.error}")

    print(f"\ntokens: prompt={result.usage.prompt_tokens}  completion={result.usage.completion_tokens}  cached={result.usage.cached_prompt_tokens}")
    print(f"duration: {result.duration_seconds:.1f}s")
    print("\nartifacts:")
    print(f"  md:   {result.markdown_path}")
    print(f"  svgs: {len(result.svg_paths)} files in {output_dir / basename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
