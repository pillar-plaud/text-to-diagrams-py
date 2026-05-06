"""Renderer 的 prompt 拼装。

System prompt 强调:只输出 <svg>...</svg> 块,严守 4px 网格,焦点 1-2 个。
User prompt 注入:模板 SVG 块、当前 DiagramSpec、style tokens。
"""

from __future__ import annotations

import json
import re

from text_to_diagrams.data import load_template
from text_to_diagrams.models import DiagramSpec
from text_to_diagrams.style.tokens import Style

_SVG_BLOCK_IN_TEMPLATE_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL | re.IGNORECASE)


RENDERER_SYSTEM = """你是 text-to-diagrams 的渲染者。给你一个 SVG 模板和一份图的内容规格,
你的任务是修改模板里的文本和坐标,生成一个具体的 SVG 块。

# 核心规则(违反会被拒绝)

1. **只输出 `<svg>...</svg>` 块本身,不要 markdown 围栏、不要任何前后说明文字。**
2. **保持模板的 viewBox 不变。** 你只改 <text>、<rect>、<line>、<path> 的内容/坐标。
3. **所有坐标、宽、高、间距必须能被 4 整除。** 这是反 AI-slop 的硬约束。
4. **焦点元素 1-2 个**,用 brand-tint 填充 + brand 描边。其他元素中性化(white / olive / stone)。
5. **节点宽度只用 128 / 144 / 160 三档,不要自创。**
6. **节点高度 32(pill) 或 64(标准) 二选一。**
7. **字号只用 7 / 9 / 12 三档。** ER 行用 10,标题特殊例外。
8. **箭头端点必须落在节点边缘**,不要留 5-10px 间距。
9. **使用提供的颜色 token 的精确 hex 值**,不要自创颜色。绝对不引入第二种 accent 色。
10. **不加 box-shadow、gradient、border-radius > 10px、emoji、装饰图标。**

# 焦点规则

提供的 spec 里 focal_element 字段告诉你哪个节点是焦点。把它填成:
  - fill: brand-tint 的 hex
  - stroke: brand 的 hex (1.2px 或 1.4px)

其他所有节点用中性配色。caption 强调的对象必须就是焦点。
"""


RENDERER_USER_TEMPLATE = """# 颜色 / 字体 token

{STYLE_BLOCK}

# 图类型: {TYPE}

# 内容规格

- 标题: {TITLE}
- 焦点元素: {FOCAL}
- caption(写在图下方,你不用输出): {CAPTION}
- 内容载荷(按你看到的字段自然消费):

```json
{CONTENT_JSON}
```

# 模板 SVG(在此基础上修改文本与坐标)

```svg
{TEMPLATE_SVG}
```

# 任务

只输出修改后的 `<svg>...</svg>` 块。不要任何其他文本。
"""


def extract_template_svg(diagram_type: str) -> str:
    """从 templates/<type>.html 里抠出 <svg>...</svg> 块。"""
    template_html = load_template(diagram_type)
    m = _SVG_BLOCK_IN_TEMPLATE_RE.search(template_html)
    if not m:
        raise ValueError(f"模板 {diagram_type}.html 里找不到 <svg> 块")
    return m.group(0)


def build_renderer_system() -> str:
    return RENDERER_SYSTEM


def build_renderer_user(spec: DiagramSpec, style: Style) -> str:
    template_svg = extract_template_svg(spec.type.value)
    return RENDERER_USER_TEMPLATE.format(
        STYLE_BLOCK=style.to_prompt_block(),
        TYPE=spec.type.value,
        TITLE=spec.title,
        FOCAL=spec.focal_element,
        CAPTION=spec.caption,
        CONTENT_JSON=json.dumps(spec.content, ensure_ascii=False, indent=2),
        TEMPLATE_SVG=template_svg,
    )
