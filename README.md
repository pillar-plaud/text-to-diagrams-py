# text-to-diagrams (Python)

Markdown 文本输入,输出**带 SVG 引用的 markdown** + 一组独立的 SVG 文件。LLM 驱动,基于 OpenAI SDK。

是 [productivity-toolkit/plugins/text-to-diagrams](../productivity-toolkit/plugins/text-to-diagrams) Claude Skill 的 Python 版本,可直接嵌业务调用。

> **Web 版** — 项目自带 FastAPI 服务 + 两栏前端(输入 / 预览),Docker 一键部署。
> `docker compose up -d --build`,浏览器打开 <http://127.0.0.1:8011> 即可。
> 详见下文 Web 章节与架构文档 [`docs/web-architecture.md`](docs/web-architecture.md)。

## 流程

```text
markdown text
   ↓ parse_outline (markdown-it-py)         纯 Python
   ↓ planner       (LLM, structured output) 1 次 LLM 调用
   ↓ renderer      (并发分发,native 优先)
       ├─ native (10 种,纯 Python,毫秒级,布局算法保证不重叠)
       └─ llm    (7 种,LLM 调用,带 Semaphore 限流)
   ↓ assembler                              纯 Python
   ↓ writer
markdown(原文 verbatim + figure 块按锚点插入) + per-figure SVG 文件
```

### 17 种类型的渲染分工

| 渲染方式 | 类型 | 为什么 |
| --- | --- | --- |
| **native (Python)** · 公式驱动 | bar-chart / line-chart / donut-chart / waterfall / candlestick | y 轴有公式,LLM 算坐标会出错 |
| **native (Python)** · 强 layout | tree / layer-stack / pyramid / timeline / swimlane | 都有确定性 layout 算法(Reingold-Tilford 等),LLM 容易布出重叠 |
| **llm** · 自由布局 | architecture / flowchart / sequence / er / state-machine / venn / quadrant | 拓扑没有"对的算法",LLM 的"理解 + 摆放"才有意义 |

Native 路径:`spec.content` 必须符合该类型的 Pydantic schema(planner 的 system prompt 里注入了所有 schema 定义引导 LLM 输出对的形状),Python 渲染器拿到 content 后直接算坐标出 SVG。**保证无 rect 重叠 + viewBox 自适应内容**。

LLM 路径:把模板 SVG 块塞给 LLM 让它改 `<text>` 和 `<rect>`,做 **SVG 结构校验 + 几何校验**(viewBox 越界 / 同行重叠 / 4px 网格 / 焦点 ≤ 2),仅在有问题时反馈重试 1 次,简单 case 零额外开销。

### Planner — 1 次 LLM 调用

输入:源 markdown + `parse_outline` 产出的大纲(headings / paragraphs 含行号 + ID)。

输出:`Plan { page_title, rationale, diagrams: [DiagramSpec, ...] }`,通过 **OpenAI structured output**(`response_format={"type":"json_schema","strict":false}`)约束 LLM 返回 JSON,然后用 Pydantic 在客户端做最终校验。**没用 `beta.parse`** —— 它强制 `strict=true`,而 `DiagramSpec.content` 是 free-form dict 不兼容。

单个 `DiagramSpec` 的形状(以一张 flowchart 为例):

```jsonc
{
  "type": "flowchart",                  // 17 种枚举之一
  "title": "用户请求的分发判定",
  "caption": "决策菱形是焦点,两条分支等权,把'问题'留给读者。",
  "focal_element": "dispatch-decision", // content 里某个节点 id,renderer 据此戴焦点色
  "content": {                          // 自由 dict,字段随 type 变化,renderer 消费
    "nodes": [
      {"id": "start", "label": "请求入站"},
      {"id": "dispatch-decision", "label": "命中规则?"},
      {"id": "fast-path", "label": "走 fast worker"},
      {"id": "slow-path", "label": "落入排队"}
    ],
    "edges": [
      {"from": "start", "to": "dispatch-decision"},
      {"from": "dispatch-decision", "to": "fast-path", "label": "yes"},
      {"from": "dispatch-decision", "to": "slow-path", "label": "no"}
    ]
  },
  "anchor": {                           // 插入位置,引用 outline 里的真实 ID
    "kind": "end-of-section",           // 也可: after-heading / after-paragraph / append
    "section_id": "h-3",                // end-of-section / after-heading 时必填
    "paragraph_id": null                // after-paragraph 时必填
  }
}
```

`content` 字段的形状跟 `type` 绑定,**分两类处理**:

- **10 种 native 类型**(bar-chart / line-chart / donut-chart / waterfall / candlestick / tree / layer-stack / pyramid / timeline / swimlane):content 必须严格符合 `content_schemas.py` 里对应的 Pydantic schema。planner system prompt 注入了所有 schema 引导 LLM 输出对的形状,renderer 用 Pydantic `model_validate` 严格校验,不符即报错。
- **7 种 LLM 类型**(architecture / flowchart / sequence / er / state-machine / venn / quadrant):content 是 free-form dict,LLM 在 planner + renderer 两端自洽地用,例如 architecture 装 `nodes` + `edges`,sequence 装 `actors` + `messages`。

**system prompt** 注入完整的 `data/diagrams.md`(选型表 + 焦点规则 + 反模式)、17 种类型枚举、锚点选择规则。

**user prompt** 注入风格 token、outline 大纲(给 LLM 看到所有合法的 section_id / paragraph_id)、源 markdown 全文。

**锚点 ID 校验**:planner 返回后立刻在 outline 里查 ID 是否真实存在。不存在(LLM 偶尔幻觉)就把错误塞回 prompt 让它重生成一次;再失败抛 `PlanningError`。这是 markdown 输出"插入位置 100% 准确"的核心保证 —— LLM 不能编造 ID。

### Renderer — 分发到 native (Python) 或 LLM

dispatcher 按 `spec.type` 决定走哪条:**10 种 native 走 Python(零 LLM 调用),7 种自由布局走 LLM**。两条路径在并发模型上略有不同。

#### Native 路径(10 种,毫秒级)

1. `model_validate(spec.content)` —— 严格校验 content 是对应 Pydantic schema
2. 调对应 renderer 函数(如 `tree.render(spec, style)`)
3. 用 `_svg.py` 里的 `node_rect` / `line_segment` / `chevron` 等拼字符串

并发上走 `asyncio.to_thread` 不阻塞 event loop。**布局算法保证不重叠 + viewBox 自适应**,不需要任何重试。

#### LLM 路径(7 种)

输入:单个 `DiagramSpec` + 该 type 的 SVG 模板(从 `data/templates/<type>.html` 抠出 `<svg>` 块)。

输出:修改后的 `<svg>...</svg>` 字符串。

**system prompt** 列死所有硬约束:只输出 `<svg>` 块、保持 viewBox、坐标 4px 整除、节点宽 128/144/160 三档、节点高 32/64 二档、字号 7/9/12 三档、焦点元素 1-2 个、箭头端点贴节点边、用提供的颜色 token 精确 hex、不加 box-shadow / gradient / emoji。

**user prompt** 注入风格 token、模板 SVG、当前 spec 的 title/caption/focal/content。

**两层条件重试**(关键):

1. **SVG 结构校验** —— 解析 XML、根必须是 `<svg>`、viewBox 存在。失败 → 反馈重试 1 次,再失败抛 `SvgValidationError`。
2. **几何校验**(`validators/geometry.py`) —— 纯 Python < 1ms,检查:
   - viewBox 越界(x < 0 / x+w > view_w / y < 0 / y+h > view_h)
   - 同 y 行 rect 水平重叠
   - 4px 网格违规
   - 焦点元素数量 ≤ 2

   有问题 → 用 `format_geometry_feedback()` 生成可操作建议(扩 viewBox 高度 / 降节点宽度档位 / 改中性配色等),反馈给 LLM 重试 1 次;**干净 → 直接返回,零额外 token**。重试后即使仍有问题也返回(best-effort,LLM 已经看了反馈)。

装饰矩形(`width<4 or height<4` 的薄矩形,如分隔线)从 4px 网格 / 重叠检查里跳过,避免误报。

**并发模型**:`asyncio.Semaphore(max_concurrency=8)` + `asyncio.gather`,LLM 路径限流;native 路径不占 semaphore 名额。每个 task 独立 try/except,单图失败装进 `RenderOutput.error`,不影响其他图。token usage 在 `asyncio.Lock` 下聚合避免竞态。

**Token 经济**:N 次 LLM renderer 调用的 system prompt 相同,触发 OpenAI 自动 prefix cache。条件重试加权后,**整体 LLM 成本只增加 ~30%**(平均每张失败率 ~30% × 多 1 次调用),不是双倍。

### 失败语义

- **planner 失败**:抛 `PlanningError`,整个调用失败(没有 plan 就没法渲染)。
- **单张图渲染失败**:不抛,失败信息记在 `result.errors[i]`;markdown 在该图本应出现的位置留 `<!-- Figure N · type · 渲染失败: ... -->` 注释,**绝不静默丢图**。
- **anchor 校验失败**(几乎不会发生,planner 已经校验过):降级 `append`,在末尾加 `<!-- anchor 解析失败 -->` 审计注释。

异常类层级(`from text_to_diagrams.exceptions import ...`):

```text
TextToDiagramsError                  # 基类
├── PlanningError                    # planner 失败 → 抛出
├── RenderingError                   # 渲染失败的基类(默认被 pipeline 吞,装进 result.errors)
│   └── SvgValidationError           # LLM 返回 SVG 不合法或重试后仍违反约束
└── AssemblyError                    # 组装阶段失败(锚点解析、文件写入等)
```

## 安装

```bash
uv sync --extra dev          # 库本身 + dev(pytest / ruff)
uv sync --extra web          # 库本身 + web(fastapi / uvicorn)
uv sync --all-extras         # 全装
```

没有 uv 时回退:`pip install -e '.[dev]'` / `pip install -e '.[web]'`。

需要 Python 3.11+。

## 用法

```python
import asyncio
from text_to_diagrams import generate_diagrams, GenerationConfig

async def main():
    text = open("source.md").read()
    result = await generate_diagrams(
        text=text,
        output_dir="out/",                    # None = 不写盘,只在 result 里返回内存对象
        output_basename="report",             # 生成 report.md + report/figure-N-*.svg
        config=GenerationConfig(
            model="gpt-4o",                   # 直调 OpenAI 用这个;LiteLLM 代理可能要带版本号
            planner_model=None,               # None = 与 model 相同;可单独指定更强的 planner
            max_concurrency=8,                # LLM 路径 Semaphore 上限
            request_timeout=60.0,             # 单次 LLM 调用超时(秒)
            max_retries=3,                    # OpenAI SDK 内部 transport 层重试(网络/限流)
            on_progress=lambda msg: print(msg),  # 进度回调,每个 stage / 每张图都会触发
        ),
    )

    # 全部产出字段
    print(result.markdown_path)               # Path 或 None(output_dir=None 时)
    print(result.markdown_content)            # 完整 markdown 文本(含 figure 引用)
    print(result.svg_paths)                   # list[Path],每张 native/LLM 渲染的 svg 文件
    print(result.svgs)                        # list[str],原始 SVG 字符串(in-memory 用)
    print(result.plan)                        # Plan 对象 — 完整规划结果,可审计
    print(result.usage.total_tokens)          # int,planner+renderer 累计
    print(result.duration_seconds)            # float

    for e in result.errors:                   # list[RenderError]
        print(f"  失败 #{e.figure_idx} {e.diagram_type}: {e.error}")

asyncio.run(main())
```

同步版本:`generate_diagrams_sync(...)`(在已有 event loop 时会拒绝运行)。

**LLM 凭证**:从环境变量读取 `OPENAI_API_KEY`(必填)与 `OPENAI_BASE_URL`(可选,走 LiteLLM / 兼容协议代理时设置)。库本身不接受 `api_key` / `base_url` 参数。

**进度回调能拿到什么**:`on_progress(str)` 在每个阶段触发,信息形如:

```text
outline: parsing markdown
outline: 2 headings, 3 paragraphs
planner: calling LLM
planner: 5 diagrams planned (18290 tok)
renderer: 5 diagrams, max_concurrency=8
render start  #1 [llm   ]: architecture — Agent 架构层级总览
render start  #2 [native]: tree — 团队分工
render done   #2 [native]: tree (0.0s)
render done   #1 [llm   ]: architecture (45.7s)
assembly: markdown with anchor insertion
```

业务侧可以接到自家的 logger / UI 进度条。

## 输出产物

```text
out/
├── report.md          # 原文 verbatim + figure 块在锚点位置插入
└── report/
    ├── figure-1-architecture.svg
    ├── figure-2-flowchart.svg
    └── ...
```

`report.md` 里 figure 块的形式:

```markdown
![Figure 1 · architecture](report/figure-1-architecture.svg)
*焦点元素的 caption。*
```

`output_dir=None` 时:不写盘,只在 `result.markdown_content` 与 `result.svgs` 里返回内存对象;markdown 里仍按相对路径引用 SVG,业务方需要自己决定怎么落地(写盘 / 上传对象存储 / 改 data URL)。

## smoke test

```bash
python scripts/smoke_test.py             # 跑 examples/case1.md
python scripts/smoke_test.py path/to/your.md
```

脚本启动时会把 demo 用的 LiteLLM 代理 key 与 base_url 写入 `OPENAI_API_KEY` / `OPENAI_BASE_URL` env(仅当 env 未设置时),所以无需手动 export。要换其他模型只需改 `LLM_MODEL` 常量。产物输出到 `out/`。

> ⚠️ 真要把仓库推到公开远端前,先把 `scripts/smoke_test.py` 里硬编码的 key 抹掉(挪到外部 secrets 文件 / 让用户自己 export env)。

## 离线测试(无 LLM)

```bash
python tests/unit/test_assembly_offline.py       # outline 解析 + 锚点插入 + 失败占位 (4 测试)
python tests/unit/test_native_renderers.py       # 10 个 native 渲染器 (输入合法 + SVG 合法 + 无重叠 + 不出界)
python tests/unit/test_geometry_validator.py     # 几何校验器 (11 测试,含 figure-3-flowchart 真实重现)
```

三套测试都不调 LLM,毫秒级跑完。CI 里都跑可以挡住绝大多数回归。

## 17 种图类型

architecture, flowchart, sequence, er, quadrant, pyramid, bar-chart, line-chart, donut-chart, state-machine, timeline, swimlane, tree, layer-stack, venn, candlestick, waterfall

LLM 在规划阶段从这 17 种里选,每种都有对应的 SVG 模板(打包在 `data/templates/`)。

## 总结图(Summary Infographic)— 实验特性

> 与上面的"分点配图"模式**并列、可插拔**的第二种产物形态。同一份输入文本,可以选择只跑分点、只跑总结图,或两者都要。删除 `summary/` 子包 + 三处入口注册即可整体下线,主流程一行不变。

### 动机

17 种图擅长"跟随文本结构、子区块配图",但对于**会议纪要、面试评估、医疗病例、案件分析**这类结论先行型短文,读者更想要一张**一图看完全部**:核心判断、因果、对比、行动项一屏交付,代替阅读散文。两种产物的差异:

| 维度 | 分点配图(diagrams) | 总结图(summary) |
| --- | --- | --- |
| 粒度 | 跟随文本结构,每张图聚焦子主题 | 整篇文本一张图,结论先行 |
| 输出 | SVG,锚点插入到 markdown 章节内 | Standalone HTML(完整 `<!DOCTYPE html>`),独立产物 |
| 数量 | 同一篇 5–10 张 | 永远 1 张 |
| LLM 调用 | planner 1 + renderer N | 抽取 1 次,**渲染零 LLM** |
| 布局 | native 公式/算法 · llm 改 SVG 模板 | 纯 Python 拼 HTML+CSS,token 驱动 |

### 设计原则

抽自 [`docs/summary_to_infographic_guide.md`](docs/summary_to_infographic_guide.md)(设计指南正文,会被注入 planner system prompt 作为单一事实来源):

1. **拆原语**:任何"总结型文本"99% 由 8 种信息原语组成 —— verdict / causal-chain / comparison / pipeline / timeline / metrics / deferred / action-items。
2. **按注意力金字塔布局**(不是按文本叙述顺序):verdict 顶部 → 主体 → deferred 弱化 → action items 收尾。读者扫图眼动是自上而下、由强到弱。
3. **统一 design token**:语义色 4 档(positive/warning/danger/info)用于状态判断;分类色最多 4 种用于实体追踪;字号 4 档,字重只用 400/500,间距走 8 的倍数。
4. **消除图表垃圾**:无 3D / 渐变 / 阴影 / emoji / box-shadow,克制即美。
5. **替读者下判断**(关键反模式):对比必须有 `WIN` 徽章,因果链末端用警示色,行动项**按 owner 分组**(不是按时间排序)。
6. **导出稳定性**:颜色全部硬编码,字体走 `-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif` fallback 链,`<meta charset="UTF-8">` + 移动端 `@media (max-width: 600px)`,纯 HTML+CSS 无 JS,任何浏览器/截图/转 PDF 都稳。

### Summary 流程

```text
markdown text
   ↓ summary planner   1 次 LLM 调用,structured output → SummarySpec
   ↓ summary renderer  纯 Python 拼 HTML+CSS,token 驱动,零 LLM
standalone HTML(单文件,内联 CSS,无 JS)
```

不需要 outline 解析(没有锚点要插入),不需要 N 张并发(永远 1 张)。整条管线比 17 种图轻得多。

### Summary 数据模型

`SummarySpec` 是 LLM 抽取的"原语集合 + 必要属性",**不含任何视觉决策**(颜色/位置/尺寸由 renderer 决定):

```python
class SummarySpec(BaseModel):
    page_title: str
    page_subtitle: str | None = None
    verdict: VerdictBlock                    # 必填,缺它管线降级跳过
    body: list[BodyBlock] = []               # 0..N: causal_chain | comparison | pipeline | timeline | metrics
    deferred: list[DeferredBlock] = []
    actions: ActionItemsBlock | None = None  # owner-grouped,不接受扁平列表
    roles: list[Role] | None = None          # pipeline / actions 里出现的角色,做图例 + 配色
```

8 种 block 的渲染对照:

| Block | 关键字段 | 渲染范式 |
| --- | --- | --- |
| `VerdictBlock` | `tag`(DECISION/RESULT/...)、`title`、`subtitle`、`tone`(info/positive/warning/danger) | 页首横条,大字号 + 状态色背景 |
| `CausalChainBlock` | `steps[].text` + `is_warning` | 垂直链式卡片 + 向下箭头,末端节点琥珀色 |
| `ComparisonBlock` | `options`、`winner_id` *(必填)*、`note` | 并排卡片,WIN 徽章 + 描边加粗,落选 `opacity: 0.65` |
| `PipelineBlock` | `roles[]`、`bottleneck_id` | 横向 pipeline,瓶颈节点贴"阻塞点"徽章 |
| `TimelineBlock` | `phases[]`(date + summary) | 横向阶段轴 |
| `MetricsBlock` | `items[](label/value/status)` | `grid-template-columns: repeat(auto-fit, minmax(180px,1fr))` |
| `DeferredBlock` | `title`、`body` | 虚线边 + DEFERRED 徽章 + `opacity: 0.85` |
| `ActionItemsBlock` | `groups: list[OwnerGroup(owner, color_id, items)]` | **强制 owner 分组**,每组顶部 `border-top: 2px solid {owner-color}` |

`Role` 持有 `name` + `color_id`(枚举:`cat-1` 紫 / `cat-2` 青绿 / `cat-3` 珊瑚 / `cat-4` 琥珀)。Planner 收集出现在 pipeline + actions 里的所有角色,**总数 ≤ 4**(超过先反馈让 LLM 合并,再失败抛 `SummaryPlanningError`)。

### Summary Planner — 1 次 LLM 调用

输入:源 markdown 全文 + style token。

输出:`SummarySpec` JSON,通过 OpenAI structured output(`response_format={"type":"json_schema","strict":false}`)约束;Pydantic 客户端做最终校验。

system prompt 内容:

- 把 [`docs/summary_to_infographic_guide.md`](docs/summary_to_infographic_guide.md) 整段注入(8 原语定义 + 布局优先级 + 反模式速查 + 颜色三原则)
- 8 种 block 的 schema 描述
- 硬约束:
  - `ComparisonBlock.winner_id` 必填,且必须命中 `options[].id` 之一
  - `ActionItemsBlock.groups` 至少 1 组,每组 `items` 至少 1 条
  - `roles` 总数 ≤ 4
  - 文本无明确结论时返回 `verdict=null`,管线层据此降级

planner system prompt 与 17 种图的 planner 是**两套独立 prompt**,不互相污染、不共享缓存。

### Summary Renderer — 纯 Python,零 LLM

每个 block 一个 `render(block, ctx) -> str` 函数,返回 HTML 片段。顶层 `render_summary(spec) -> str`:

1. 拼完整文档骨架(`<!DOCTYPE html>` + `<html lang>` + `<head>` 含 charset/viewport/title + `<style>` token + `<body>`)
2. 按注意力优先级顺序拼 block:`page header → verdict → legend(若 roles 非空)→ body grid → deferred → actions`
3. body grid 自动布局策略:
   - 1 个 block:`grid-template-columns: 1fr`
   - 2 个窄 block(causal_chain / comparison / metrics)并排:`minmax(0,1fr) minmax(0,1.3fr)`
   - 任何 wide block(pipeline / timeline)`grid-column: 1 / -1` 跨整行
4. `@media (max-width: 600px)` 全部退化成单列、`pipeline-arrow { transform: rotate(90deg); }`

renderer **不依赖外部 CSS 变量**,所有 token 在 `<style>:root { ... }</style>` 里硬编码,单文件离开任何环境都能打开。也不复用 17 种图的 `style/tokens.py`(那套是 SVG 颜色 token,这里需要 HTML/CSS 的语义色 + 分类色,**两套并列共存,改各自不互相影响**)。

### 公开 API(与 `generate_diagrams` 并列)

```python
from text_to_diagrams import generate_summary, SummaryConfig

result = await generate_summary(
    text=source_md,
    output_dir="out/",                     # None = 不写盘,只返回 result.html_content
    output_basename="report",              # 写出 out/report-summary.html
    config=SummaryConfig(
        model="gpt-5.5",                   # 单次 LLM 抽取,选 reasoning 模型更稳
        request_timeout=60.0,
        on_progress=lambda msg: print(msg),
    ),
)

result.html_content          # str,完整 standalone HTML
result.html_path             # Path | None
result.spec                  # SummarySpec — 抽取结果,可审计
result.usage.total_tokens
result.duration_seconds
result.skipped               # bool,True = LLM 判定文本不适合总结图(无 verdict)
result.skip_reason           # str | None
```

同步版本 `generate_summary_sync(...)`,不接受 `api_key` / `base_url` 参数(与 `generate_diagrams` 一致,凭证从 env 读)。

### Summary 输出产物

```text
out/
├── report.md                # 17 种图模式产物(可选)
├── report/...               # SVG 文件夹(可选)
└── report-summary.html      # 总结图,单文件 standalone,可直接浏览器打开 / 截图 / 转 PDF / 邮件附件
```

### 可插拔性的实现保证

整个特性挂在三个明确的边界上,删除任意一个即把它从对应入口下线:

1. **物理隔离**:全部代码在 `src/text_to_diagrams/summary/` 子包内。删掉这个目录 + `__init__.py` 里两行 export,库侧 17 种图一行不变。
2. **HTTP API 开关**(server 侧):`POST /api/generate` 加可选字段 `mode: "diagrams" | "summary" | "both" = "diagrams"`,默认与现状完全兼容:
   - `mode="diagrams"`(默认):走原 pipeline,响应不含 `summary_html`
   - `mode="summary"`:**只**调 `generate_summary`,响应只含 `summary_html` + `spec` + `usage`
   - `mode="both"`:`asyncio.gather` 并发跑两条管线,响应同时含 `markdown` 和 `summary_html`
3. **前端开关**:输入区上方加一个 segmented control(`分点配图 / 总结图 / 两者`),状态本地 `localStorage` 持久化。前端组件独立,不动现有 markdown 预览逻辑。预览区在选中"总结图"或"两者"时,用 `<iframe sandbox="allow-same-origin" srcdoc="...">` 渲染 standalone HTML,**用 iframe 边界隔离 CSS 作用域**,避免总结图的 `:root { ... }` token 污染外层应用样式。

### Summary 失败语义

| 情况 | 处理 |
| --- | --- |
| Planner 返回 `verdict=null` | 不抛错,`result.skipped=True` + `skip_reason`,调用方决定降级(web 端可自动回退 17 种图模式) |
| `roles` > 4 | 重试 1 次 prompt 让 LLM 合并角色;再失败抛 `SummaryPlanningError` |
| `ComparisonBlock.winner_id` 缺失或不命中 | 反馈重试 1 次;再失败抛 `SummaryPlanningError` |
| `ActionItemsBlock` 给了扁平列表(无 owner 分组) | Pydantic 校验直接拒,反馈重试 1 次;再失败抛 `SummaryPlanningError` |
| Renderer 异常 | 理论上不会(纯 Python 模板)。一旦发生不静默吞,向上抛 `SummaryRenderingError` |

异常类层级:

```text
TextToDiagramsError
├── PlanningError
│   └── SummaryPlanningError       # ← 新增
├── RenderingError
│   ├── SvgValidationError
│   └── SummaryRenderingError      # ← 新增
└── AssemblyError
```

### 文件结构(新增部分)

```text
src/text_to_diagrams/
├── ... (现有文件全部保持不变)
└── summary/                        ← 新增子包,可整体删除
    ├── __init__.py                 # export generate_summary / SummarySpec / SummaryConfig
    ├── api.py                      # generate_summary / generate_summary_sync
    ├── pipeline.py                 # 1 LLM 调用 → render
    ├── models.py                   # SummarySpec + 8 种 Block + Role + SummaryConfig/Result
    ├── exceptions.py               # SummaryPlanningError / SummaryRenderingError
    ├── planning/
    │   ├── planner.py              # LLM 抽取 + Pydantic 校验 + 角色数量校验 + 反馈重试
    │   └── prompts.py              # system/user prompt 拼装
    ├── rendering/
    │   ├── document.py             # 顶层模板 + <style> token 注入 + 文档骨架
    │   ├── layout.py               # body grid 自动布局策略(1/2/3+ 块、wide block 跨整行)
    │   └── blocks/
    │       ├── verdict.py
    │       ├── causal_chain.py
    │       ├── comparison.py
    │       ├── pipeline.py
    │       ├── timeline.py
    │       ├── metrics.py
    │       ├── deferred.py
    │       └── action_items.py
    └── data/
        └── summary-design.md       # 设计指南正文(从 docs/ 同步),注入 planner system prompt

docs/
└── summary_to_infographic_guide.md # 设计指南源文件(也是 README 引用的 single source of truth)
```

server 侧改动(三处,可逆):

```text
server/app.py                       # 加 mode 字段处理 + 可选 summary 路由分支
server/static/index.html            # 加模式切换 segmented control
server/static/app.js                # mode 状态管理 + iframe 渲染 summary_html
```

### 测试策略(纯离线,毫秒级)

```text
tests/unit/test_summary_models.py    # SummarySpec 校验:winner_id 命中、roles ≤ 4、actions 必须分组
tests/unit/test_summary_renderer.py  # 8 个 block 各自的 HTML 片段(snapshot,断言关键 class / 文本)
tests/unit/test_summary_layout.py    # 顶层布局:1/2/3 块的 grid 列数、wide block 跨整行、移动端 media query 存在
```

不调 LLM,跑过即说明:模型层 + 渲染层 + 布局层都按 token 走,导出稳定。CI 里加进现有"离线测试"行列。

### 实现里程碑(非阻塞)

1. **M1 库内可跑**:`summary/` 子包 + `generate_summary` API + 8 个 block 渲染器 + 离线测试
2. **M2 web 集成**:`/api/generate` 加 `mode` 字段 + 前端 segmented control + iframe 预览
3. **M3 体验打磨**:`mode="both"` 下两条管线并发跑、错误降级文案、移动端样式回退验证

每个 milestone 都是可独立合并的小 PR,不需要一次性全做完。

## 项目结构

```text
src/text_to_diagrams/
├── api.py                      # 公开入口 generate_diagrams / *_sync
├── pipeline.py                 # 端到端编排
├── models.py                   # 核心 dataclass / Pydantic 模型(Plan, DiagramSpec, Anchor, GenerationConfig/Result, ...)
├── exceptions.py               # 异常层级:TextToDiagramsError → PlanningError / RenderingError / SvgValidationError / AssemblyError
├── content_schemas.py          # 10 种 native 类型的 content schema
├── markdown/outline.py         # 源 md → headings/paragraphs(锚点候选)
├── planning/                   # 规划阶段(LLM × 1)
│   ├── planner.py              # 调 LLM + 锚点 ID 校验
│   └── prompts.py              # system/user prompt 拼装
├── rendering/
│   ├── dispatcher.py           # native 优先 / LLM 兜底,Semaphore 限流
│   ├── llm_render.py           # 7 种 LLM 类型的渲染逻辑(两层条件重试)
│   ├── prompts.py              # LLM renderer 的 prompt 拼装
│   └── native/                 # 10 个 native 渲染器
│       ├── _svg.py             # 【基础层】所有 native 都用
│       ├── _chart.py           # 【中间层】4 种笛卡尔图表用
│       ├── tree.py             # Reingold-Tilford 递归布局
│       ├── layer_stack.py
│       ├── pyramid.py
│       ├── timeline.py
│       ├── swimlane.py
│       ├── bar_chart.py
│       ├── line_chart.py
│       ├── donut_chart.py      # 极坐标,不依赖 _chart.py
│       ├── waterfall.py
│       └── candlestick.py
├── assembly/markdown_doc.py    # 原文 verbatim + figure 块按锚点插入
├── validators/                 # 输出校验
│   ├── svg_validator.py        # SVG 结构校验:XML 合法 + viewBox 存在
│   └── geometry.py             # 几何校验:viewBox 越界 / 同行重叠 / 4px 网格 / 焦点 ≤ 2
├── style/tokens.py             # 颜色 + 字体 token (single source of truth)
├── llm/client.py               # AsyncOpenAI 薄封装
└── data/                       # 打包数据
    ├── templates/<type>.html   # 17 个 SVG 模板(LLM 类型用 + native 兜底参考)
    ├── diagrams.md             # 设计规范,注入 planner system prompt
    └── default-style.md        # 默认 style 描述(参考用,实际默认值在 style/tokens.py)
```

### 两个共享辅助模块

```text
_svg.py        ← 基础层。10/10 native 都用
   │
   ├─→ tree / layer_stack / pyramid / timeline / swimlane    (5 个 layout 类直接用)
   │
   └─→ _chart.py  ← 中间层。给"笛卡尔坐标系图表"额外提供 y 轴工具
          │
          └─→ bar / line / waterfall / candlestick    (4 个用)
                (donut 是极坐标,跳过 _chart,只用 _svg)
```

#### `_svg.py` — 基础渲染层

封装"我们家的设计系统"(kami 风格、4px 网格、focal 规则、chevron 箭头)成可复用的拼接函数。**所有 native renderer 出来的 SVG 风格统一,就是因为它们都通过这个文件下笔**。

主要 API:

| 类别 | 内容 |
| --- | --- |
| 设计 token 常量 | `NODE_WIDTHS=(128,144,160)` / `NODE_HEIGHT_STD=64` / `FONT_SIZE_NAME=12` 等 |
| 网格对齐 | `align4(v)` / `round4(v)` / `esc(text)` |
| 公共片段 | `defs_block` / `background_block` / `svg_envelope` / `title_text` / `caption_text` |
| 文本 | `text(x, y, content, fill, size, family, weight, anchor, style)` —— 自动转义 + 选字体栈 |
| 节点 | `NodeBox` dataclass + `node_rect(node, style)`(focal/external/普通三种配色,自动文本布局) |
| 连线 | `line_segment(x1,y1,x2,y2,s,focal)` / `chevron(x,y,s,focal)` |

改 `Style.default()` 颜色 → `_svg.py` 自动用新值 → 10 个 renderer 全部跟随。

#### `_chart.py` — 笛卡尔坐标系图表的轴工具

只服务 "x 是类目/时间、y 是数值" 的 4 种图表(bar / line / waterfall / candlestick)。把 `diagrams.md §6` 的公式落地成 Python:

| 函数 | 作用 |
| --- | --- |
| `y_to_screen(value, y_max)` | 数据值 → 屏幕 y(对应 §6 的 `bar_top_y = 320 - bar_height`) |
| `auto_y_max(values)` | 自动选 y 轴上界,向上取整到 1/2/5/10/... 倍数 |
| `y_axis_grid(y_max, style)` | 5 条虚线网格 + 刻度标签 + baseline |
| `y_axis_label(label, style)` | 旋转 -90° 的 y 轴名称 |
| `x_label(text, x, style)` | x 轴下方的类目标签 |
| 布局常量 | `CHART_W=720` / `CHART_H=260` / `CHART_X=96` 等(数据区固定布局) |

donut chart 工作在**极坐标**(角度 + 半径),公式 `outer_x = cx + R × cos(angle × π/180)`,跟 y 轴 grid 完全无关 —— 所以 `donut_chart.py` 跳过 `_chart.py`,只 import `_svg.py`。

### 改动影响速查

| 改动 | 影响范围 |
| --- | --- |
| `_svg.py::node_rect` | 全 10 个 renderer 节点样式变 |
| `_svg.py::chevron` | 全 10 个 renderer 箭头变 |
| `_chart.py::y_axis_grid` | bar / line / waterfall / candlestick 网格变 |
| `_chart.py::auto_y_max` | 上述 4 个的自动量纲变 |
| `donut_chart.py` 内部 | 只影响 donut |
| `Style.default()` 颜色 | 全部 native 图换色(因为 `_svg.py` 都从 `Style` 取色) |

## Web 服务 + Docker 部署

项目自带一个**两栏 Web 应用**:左侧 markdown 输入,点 `生成图` 按钮,右侧实时渲染原文 + 自动插入的 SVG。

**关键设计**:SVG **不写盘、不存 base64**,后端把每张 SVG **直接内联到返回的 markdown 里**(`<svg>...</svg>`),前端 markdown-it 开 `html: true` 渲染。请求结束 SVG 字符串就被 GC,**零持久化、刷新即清空**,符合用户预期且省 ~33% 体积(对比 base64)。

完整架构见 [`docs/web-architecture.md`](docs/web-architecture.md)。

### 本地开发(uv)

```bash
uv sync --extra web                                # 装库本身 + fastapi + uvicorn
export OPENAI_API_KEY=sk-...
export OPENAI_BASE_URL=https://...                 # 用 LiteLLM / Azure 等代理时设置
uv run uvicorn server.app:app --reload --port 8011
# 浏览器:http://127.0.0.1:8011
```

> 没有 uv 的话:`pip install -e '.[web]'` + `uvicorn server.app:app --reload --port 8011` 也行。
>
> 模型名 / 并发 / 超时等参数在 [`server/app.py`](server/app.py) 顶部以常量形式定义,改这些直接编辑该文件即可,不通过 env 注入。

### Docker(推荐)

```bash
cp .env.example .env
# 编辑 .env,至少填 OPENAI_API_KEY
docker compose up -d --build
# 浏览器:http://127.0.0.1:8011
```

镜像基于 `python:3.11-slim`,在镜像内部用 `pip install .[web]` 把库 + fastapi + uvicorn 一次装齐(容器里不需要 uv,直接用 pip 更轻)。单进程同源托管前端,**不挂 nginx**;凭证从容器 env 读,**不进镜像**。

### HTTP API

`POST /api/generate`:

```jsonc
// request
{ "text": "# 标题\n\n正文..." }

// response
{
  "markdown": "...<svg viewBox=...>...</svg>\n*caption*\n...",
  "plan":     { "page_title": "...", "diagrams": [...] },
  "errors":   [],
  "usage":    { "prompt_tokens": ..., "completion_tokens": ..., "total_tokens": ... },
  "duration_seconds": 42.3
}
```

`GET /api/health` → `{"status":"ok"}`(K8s/compose 健康检查)。

### 环境变量速查

只有 LLM 凭证走 env(便于不同部署环境复用同一镜像);其他都是 [`server/app.py`](server/app.py) 顶部常量。

| 变量 | 用途 |
| --- | --- |
| `OPENAI_API_KEY` | 必填,LLM 凭证 |
| `OPENAI_BASE_URL` | 可选,走 LiteLLM / Azure / 其他兼容协议代理时设置 |

`server/app.py` 顶部的常量(改这些请直接编辑代码后重新 build):

| 常量 | 默认 | 用途 |
| --- | --- | --- |
| `LLM_MODEL` | `gemini-3-flash-preview` | renderer 用模型(7 种 LLM 类型图各调一次,N 次并发,优先选 flash) |
| `PLANNER_MODEL` | `gpt-5.5` | planner 用模型(reasoning 模型,structured output 稳;1 次调用慢点可接受) |
| `MAX_CONCURRENCY` | `8` | LLM 路径并发上限 |
| `REQUEST_TIMEOUT` | `300.0` | 单次 LLM 调用超时(秒,= 5 min) |
| `MAX_INPUT_CHARS` | `60000` | 单次请求 markdown 字符上限 |
| `LISTEN_PORT` | `8011` | 监听端口(docker-compose 也对外映射 8011) |

## 已实现

- Markdown outline 解析(headings + paragraphs + 行号)
- Planner:LLM 结构化输出 + per-type content schema 引导,锚点 ID 校验+一次重试
- **Native renderer × 10**(bar / line / donut / waterfall / candlestick / tree / layer-stack / pyramid / timeline / swimlane),纯 Python,毫秒级,**布局算法保证不重叠 + viewBox 自适应**
- LLM renderer × 7(architecture / flowchart / sequence / er / state-machine / venn / quadrant),改 SVG 模板
- **两层条件重试**(LLM renderer):
  - SVG 结构校验(XML 合法 + viewBox)→ 失败重试 1 次
  - **几何校验**(viewBox 越界 / 同行重叠 / 4px 网格 / 焦点 ≤ 2)→ 仅在有问题时重试,简单 case 零额外开销
- 并发渲染:native 走线程池(不阻塞 event loop),LLM 走 Semaphore 限流,单图失败隔离
- Markdown 锚点 ID 精确插入,失败图保留 HTML 注释占位
- usage / 错误 / 时长聚合返回
- **总结图模式(Summary Infographic)**:与 17 种图并列、可插拔
  - `generate_summary` 公开 API(`async` + `_sync` 包装),与 `generate_diagrams` 调用风格一致
  - 8 种信息原语模型 + 强校验(winner_id 必填、actions 必须 owner 分组、roles ≤ 4、role_id 引用必须命中)
  - 1 次 LLM 调用 → Pydantic 校验失败反馈重试 1 次
  - 纯 Python HTML 渲染器,token 驱动(`tokens.py`),**零 LLM 渲染**;输出 standalone `<!DOCTYPE html>`,可直接浏览器打开 / 截图 / 转 PDF
  - 自动布局策略(`layout.py`):narrow block 两两并排、wide block 跨整行、移动端 media query 退化为单列
  - HTTP `mode` 字段:`diagrams`(默认,与原行为兼容)/ `summary` / `both`(并发跑两条管线)
  - 前端 segmented control 切模式 + `<iframe sandbox srcdoc>` 隔离样式作用域
  - 31 个新增离线测试覆盖模型 / 渲染器 / 布局,毫秒级跑完;无 LLM 凭证时自动跳过 LLM 路径
