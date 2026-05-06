"""把 markdown 里的 ![Figure N · type](path/figure-N-type.svg) 替换成内联 <svg>。

Web 场景专用:`generate_diagrams(output_dir=None)` 返回的 markdown_content 里,
图引用是相对路径(因为没真写盘);Web 端要把这些路径替换成 result.svgs[i] 的原始 SVG 字符串,
直接内联到 markdown,前端 markdown-it 开 html: true 一渲染就出图。
"""

from __future__ import annotations

import re

from text_to_diagrams.models import RenderError


# 匹配:![Figure 3 · flowchart](anything/figure-3-flowchart.svg)
# 容忍替换前后的可选空格/换行,以图序号 N 为唯一锚点
_FIGURE_REF_RE = re.compile(
    r"!\[Figure\s+(\d+)\s+·\s+[a-z\-]+\]\([^)]*figure-\1-[a-z\-]+\.svg\)"
)


def inline_svgs_into_markdown(
    *,
    markdown: str,
    svgs: list[str],
    errors: list[RenderError],
) -> str:
    """返回新 markdown,所有 figure 图片引用被替换成原始 <svg> 块。

    参数:
        markdown: result.markdown_content
        svgs:     result.svgs(下标 i 对应 figure_idx = i+1)
        errors:   失败图列表,用于在 svgs[i] 为空字符串时跳过(失败位置 markdown 里
                  本来就是 HTML 注释,不会匹配 figure 引用)

    设计说明:
    - 用 figure 序号 N 做锚点(re backref \\1),不依赖具体路径,
      所以 output_basename 怎么变都不影响。
    - 替换不进 caption(markdown 的 *caption* 那一行),让斜体语义保留。
    - 找不到对应 svg(svgs[N-1] 为空)的话,把整段图引用换成 HTML 注释,
      避免前端渲染出一个坏图标。
    """
    failed_indices = {e.figure_idx for e in errors}

    def _sub(m: re.Match[str]) -> str:
        idx = int(m.group(1))
        if idx in failed_indices:
            return f"<!-- Figure {idx} · 渲染失败 -->"
        try:
            svg = svgs[idx - 1]
        except IndexError:
            return f"<!-- Figure {idx} · SVG 缺失 -->"
        if not svg:
            return f"<!-- Figure {idx} · SVG 为空 -->"
        return svg

    return _FIGURE_REF_RE.sub(_sub, markdown)
