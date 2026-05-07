"""总结图 smoke test。读取一段文本,跑 generate_summary,产物写到 out/。

用法:
    python scripts/smoke_summary.py
    python scripts/smoke_summary.py path/to/your.md

运行前需要在环境变量里配置 OPENAI_API_KEY;如使用代理,同时配置 OPENAI_BASE_URL。
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

LLM_MODEL = os.environ.get("SUMMARY_SMOKE_MODEL", "claude-opus-4-6")

from text_to_diagrams import SummaryConfig, generate_summary  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


SAMPLE_TEXT = """# 会议纪要 · skill 替换决策

明天就要 showcase。当前的 timeline 图能看,但 timeline 上字太多,主要原因是
原始 query 抽取的文字过多,系统截取后塞进图表导致视觉拥挤。本质是 prompt /
抽取策略问题,不是单纯的视觉风格问题。

## 方案选择

讨论了两个方案:

- 方案 A:嘉豪原 chart skill。已经在系统内,无需替换。但视觉效果偏弱。
- 方案 B:Pillar/Peter 新版本。接近周晋预期,且与 CC 结构兼容。差异点主要在
  reference 与 template 引用,适配成本不高。

**决定:**先换更好的方案 B 上线,再迭代更合适的。不追求架构洁癖,最短路径降低
showcase 风险。

## 执行链路

- Pillar Liang 提供 text-to-chart skill 文件。
- 嘉豪拉群 + 确认适配,判断成本不高。
- **阻塞点:**最终需要上进替换 system id 中的 skill,因为嘉豪没权限。

## 暂缓事项

YAML 子文件是否必要?嘉豪倾向可以内联进 skill 主体。不阻塞明天上线,后续讨论。

## 行动项

- @上进:替换 system id 中的 skill 为新版本,群内同步效果。
- @嘉豪:拉群 + 发系统 skill 结构给 Pillar 用于适配;后续与上进讨论 YAML 是否保留。
- @Pillar Liang:分享 text-to-chart skill 文件给嘉豪和上进。
"""


async def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
        if not src.exists():
            print(f"输入文件不存在: {src}", file=sys.stderr)
            return 1
        text = src.read_text(encoding="utf-8")
        basename = src.stem
    else:
        text = SAMPLE_TEXT
        basename = "summary-demo"

    output_dir = repo_root / "out"
    if not os.environ.get("OPENAI_API_KEY"):
        print(
            "缺少 OPENAI_API_KEY;如使用代理,同时设置 OPENAI_BASE_URL。",
            file=sys.stderr,
        )
        return 1

    def progress(msg: str) -> None:
        print(f"  · {msg}")

    print(f"output_dir: {output_dir}")
    print(f"basename:   {basename}")
    print("---")

    result = await generate_summary(
        text=text,
        output_dir=output_dir,
        output_basename=basename,
        config=SummaryConfig(model=LLM_MODEL, on_progress=progress),
    )

    print("---")
    if result.skipped:
        print(f"已跳过总结图: {result.skip_reason}")
        return 0

    spec = result.spec
    assert spec is not None
    print(f"page_title: {spec.page_title}")
    print(f"verdict:    [{spec.verdict.tag}] {spec.verdict.title}")
    print(f"body:       {len(spec.body)} blocks ({[type(b).__name__ for b in spec.body]})")
    print(f"deferred:   {len(spec.deferred)} items")
    print(f"actions:    {len(spec.actions.groups) if spec.actions else 0} owner groups")
    print(f"roles:      {len(spec.roles)} ({[r.name for r in spec.roles]})")
    print(
        f"\ntokens: prompt={result.usage.prompt_tokens}  "
        f"completion={result.usage.completion_tokens}  "
        f"cached={result.usage.cached_prompt_tokens}"
    )
    print(f"duration: {result.duration_seconds:.1f}s")
    print(f"\nartifact: {result.html_path}")
    print(f"  → 用浏览器打开:open {result.html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
