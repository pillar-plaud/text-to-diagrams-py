"""一次性复现脚本:state-machine 渲染问题。
使用与 server/app.py 一致的双模型配置(planner=gpt-5.5, renderer=gemini-3-flash-preview)。
"""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from text_to_diagrams import GenerationConfig, generate_diagrams  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


async def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    src_path = repo_root / "examples" / "repro_state_machine.md"
    out_dir = repo_root / "out_repro"

    text = src_path.read_text(encoding="utf-8")

    def progress(msg: str) -> None:
        print(f"  · {msg}")

    result = await generate_diagrams(
        text=text,
        output_dir=out_dir,
        output_basename=src_path.stem,
        config=GenerationConfig(
            model="gemini-3-flash-preview",
            planner_model="gpt-5.5",
            max_concurrency=8,
            request_timeout=300.0,
            max_retries=0,
            on_progress=progress,
        ),
    )
    print("---")
    print(f"diagrams planned: {len(result.plan.diagrams)}")
    for i, d in enumerate(result.plan.diagrams, 1):
        a = d.anchor
        loc = a.section_id or a.paragraph_id or "<append>"
        print(f"  #{i:>2} {d.type.value:<14} anchor={a.kind.value:<18} → {loc}  | {d.title}")
    if result.errors:
        print(f"\nerrors ({len(result.errors)}):")
        for e in result.errors:
            print(f"  #{e.figure_idx} {e.diagram_type}: {e.error}")
    print(f"\nartifacts at {out_dir / src_path.stem}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
