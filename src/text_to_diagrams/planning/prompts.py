"""Planner 的 prompt 拼装。

System prompt 包含设计规范(diagrams.md)、17 种类型的选型表、focal 规则、反模式 +
**每种 native 类型的 content schema**(让 LLM 输出能被 native renderer 反序列化的形状)。
User prompt 包含源 markdown + 预解析的锚点候选。
"""

from __future__ import annotations

import json

from text_to_diagrams.content_schemas import NATIVE_CONTENT_SCHEMAS
from text_to_diagrams.data import load_diagrams_catalog
from text_to_diagrams.markdown.outline import MdOutline
from text_to_diagrams.models import ALL_DIAGRAM_TYPES
from text_to_diagrams.style.tokens import Style

PLANNER_SYSTEM = """你是 text-to-diagrams 的规划者。给你一段 markdown 源文,你的任务是:

1. 通读全文,识别所有具有结构(层级、量级、方向、顺序、交集、分解)的论点。
2. 把这些论点分组,每组对应一张图。
3. 为每组挑选最合适的图类型(从下面 17 种里选)。
4. 决定每张图插入到源 markdown 的哪个位置(用提供的锚点候选 ID)。

# 17 种图类型(只能从这里选)

{ALL_TYPES}

# 设计规范(必读)

{DIAGRAMS_CATALOG}

# 选图原则

- 关键判断:"一段写好的文字会比这张图教会读者更少吗?" 否,就别画。
- 不要为了凑数加图。短文本可能只需要 1 张,长技术文档可能需要 10+ 张。
- 每张图必须有 1-2 个焦点元素(focal_element 字段),其他元素中性化。
- 同一类信息只画一次(不要两张流程图说同一件事)。
- 超过 6 张图时,在 section_groupings 里按源文档章节分组。

# 锚点选择规则

锚点决定图块插入到源 markdown 的哪一行。**必须**从用户消息里"锚点候选"列出的 ID 选,不要自己编。

- `end-of-section` + section_id: 默认选项。读者读完该 section 的散文再看图。
- `after-heading` + section_id: 图为该 section 提供上下文,读者先看图再读散文。
- `after-paragraph` + paragraph_id: 中段插入,适合图直接说明某一段的内容。
- `append`: 仅当图是全文性总览(贯穿多个 section)时使用。

# 内容载荷(content)规则

下面 10 种类型(我们叫"native 类型")由确定性的 Python 渲染器画图,**content 字段必须严格符合下方
对应的 JSON Schema**;不符合会校验失败。

{NATIVE_SCHEMAS_BLOCK}

剩下 7 种类型(architecture / flowchart / sequence / er / state-machine / venn / quadrant)由 LLM
渲染,content 是自由 dict —— 装节点列表 / 边 / 数据点等,renderer 知道怎么用。

# 输出要求

返回符合 schema 的 Plan JSON。每个 DiagramSpec 都要决定 type、title、caption、focal_element、
content、anchor。content 形状由上面的规则决定。
"""


PLANNER_USER_TEMPLATE = """# 风格(参考,不要改;你只决定内容,不画 SVG)

{STYLE_BLOCK}

# 锚点候选(必须从这里选 ID)

{OUTLINE_BLOCK}

# 源 markdown 全文

```markdown
{SOURCE_TEXT}
```

请输出 Plan。
"""


def _build_native_schemas_block() -> str:
    """为每种 native 类型生成一段 schema 说明,塞进 system prompt。"""
    blocks: list[str] = []
    for type_name in sorted(NATIVE_CONTENT_SCHEMAS.keys()):
        schema_cls = NATIVE_CONTENT_SCHEMAS[type_name]
        schema = schema_cls.model_json_schema()
        # 移除冗长的 title / description metadata,只留结构
        schema_str = json.dumps(schema, ensure_ascii=False, indent=2)
        blocks.append(
            f"### type = {type_name!r}\n\n```json\n{schema_str}\n```"
        )
    return "\n\n".join(blocks)


def build_planner_system() -> str:
    return PLANNER_SYSTEM.format(
        ALL_TYPES=", ".join(ALL_DIAGRAM_TYPES),
        DIAGRAMS_CATALOG=load_diagrams_catalog(),
        NATIVE_SCHEMAS_BLOCK=_build_native_schemas_block(),
    )


def build_planner_user(source_text: str, outline: MdOutline, style: Style) -> str:
    return PLANNER_USER_TEMPLATE.format(
        STYLE_BLOCK=style.to_prompt_block(),
        OUTLINE_BLOCK=outline.to_prompt_block(),
        SOURCE_TEXT=source_text,
    )
