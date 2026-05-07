# Web 部署架构

把 `text-to-diagrams` 这个 Python 库包成一个**两栏 Web 应用**(左输入 / 右预览),Docker 一键部署。

---

## 1. 总览

```text
┌────────────────────────────────────────────────────────────────────┐
│  浏览器 (单页)                                                     │
│  ┌──────────────────────┐  ┌────────────────────────────────────┐  │
│  │ 输入(textarea)       │  │ 预览(markdown + 内联 SVG)         │  │
│  │ markdown 文本         │  │ markdown-it 渲染,<svg> 直接显示   │  │
│  │                      │  │                                    │  │
│  │ [生成图]             │  │  · 加载态、错误态、token usage    │  │
│  └──────────────────────┘  └────────────────────────────────────┘  │
└──────────────────────────────│─────────────────────────────────────┘
                                │ POST /api/generate { text }
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│  FastAPI 进程(uvicorn)                                            │
│  ┌─────────────────┐   ┌──────────────────────────────────────┐   │
│  │ GET  /          │   │ POST /api/generate                   │   │
│  │ GET  /static/*  │   │  ↓                                   │   │
│  └─────────────────┘   │  generate_diagrams(output_dir=None)  │   │
│                        │  ↓                                   │   │
│                        │  inline_svgs_into_markdown(...)      │   │
│                        │  ↓                                   │   │
│                        │  return JSON { markdown, ... }       │   │
│                        └──────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────┘
                                │ OpenAI / LiteLLM
                                ▼
                          上游 LLM
```

**单镜像、单进程、无外部依赖**(不需要数据库 / Redis / 对象存储)。

---

## 2. 关键决策

### 2.1 SVG 不落盘,直接内联到 markdown

库本来支持两种模式:`output_dir=<path>` 写盘,`output_dir=None` 只在内存里返回 `markdown_content + svgs[]`。Web 场景选 **None**,理由:

- **页面一刷就清空,落盘没意义** —— 用户原话。
- **用 base64 data URL 比直接内联 `<svg>` 大 ~33%**(SVG 是文本,base64 反而膨胀);base64 还会切断 CSS 继承(SVG 里 `currentColor` / `font` 失效)。
- **直接内联**:把 markdown 里的 `![Figure N · type](path/figure-N-type.svg)` 替换成 `<svg ...>...</svg>`,前端 markdown-it 开 `html: true` 即可渲染。
- 单次请求结束 SVG 字符串就被 GC,**零持久化**。

### 2.2 后端是无状态的薄壳

- 不存任何用户数据(不写盘、不入库)。
- 任意水平扩展只需要起多个容器 + 前面挂个负载均衡。
- LLM 凭证从 env 读,不暴露给前端。

### 2.3 前端不引入构建步骤

- 单文件 `index.html` + `style.css` + `app.js`,三个文件都是手写的、可读的纯文本。
- markdown-it 走 CDN(jsdelivr),离线场景可以下到 `static/vendor/`。
- 不引 React/Vue/打包器,把复杂度留给后端的图表生成本身。

### 2.4 Docker 镜像策略

- 基础:`python:3.11-slim`(~120 MB)。
- 镜像里用 `pip install .[web]` 把库 + fastapi + uvicorn 一次装齐(容器场景没必要再叠 uv)。
- 静态文件 `server/static/` 也装到镜像里,uvicorn 同源托管,**不挂 nginx**(单进程足够,降低运维复杂度)。
- 仅 `OPENAI_API_KEY` / `OPENAI_BASE_URL` 走 env,其他参数(模型名、并发、超时、字符上限等)在 `server/app.py` 顶部以常量定义。

---

## 3. HTTP 接口

### 3.1 `POST /api/generate`

**请求**:

```json
{
  "text": "# 标题\n\n正文...",
}
```

**响应** `200`:

```json
{
  "markdown": "# 标题\n\n正文...\n<svg viewBox=...>...</svg>\n*caption*\n...",
  "plan": {
    "page_title": "...",
    "rationale": "...",
    "diagrams": [ { "type": "tree", "title": "...", "anchor": {...} } ]
  },
  "errors": [ { "figure_idx": 3, "diagram_type": "flowchart", "error": "..." } ],
  "usage": { "prompt_tokens": 12345, "completion_tokens": 678, "cached_prompt_tokens": 9000 },
  "duration_seconds": 42.3
}
```

**失败** `4xx/5xx`:

```json
{ "detail": "PlanningError: ..." }
```

`PlanningError` 整个失败(没法继续);**单图渲染失败不算失败**,在 `errors[]` 里报告,markdown 对应位置留 HTML 注释占位。

### 3.2 `GET /` / `GET /static/{file}`

托管 SPA 静态资源。无路由复杂度。

### 3.3 `GET /api/health`

`{"status":"ok"}`,K8s/docker-compose 健康检查用。

---

## 4. 内联 SVG 替换逻辑

库返回的 markdown 形如:

```markdown
正文段落...

![Figure 1 · architecture](output/figure-1-architecture.svg)
*焦点元素的 caption。*

下一段...
```

后端在返回前对每张图做替换:

```text
匹配:  ![Figure {N} · {type}]({basename}/figure-{N}-{type}.svg)
替换:  <svg ...>...</svg>     ← 来自 result.svgs[N-1]
```

caption 不动(markdown 自带斜体语义)。失败的图本来就是 HTML 注释,不需要替换。

实现见 `src/text_to_diagrams/web_inline.py`(新增的小工具模块)。

---

## 5. 前端渲染

```js
const md = window.markdownit({ html: true, linkify: true, breaks: false });
preview.innerHTML = md.render(response.markdown);
```

- `html: true` 让 `<svg>` 块原样输出。
- 不需要 sanitize:**markdown 来自后端**,且 SVG 由我们自己的渲染器构造,信任。
  - 如果未来开放第三方 SVG,要在 server 侧对 SVG 做 allowlist。
- CSS 给 `.preview svg { max-width: 100%; height: auto; }` 让图自适应栏宽。

---

## 6. 安全 / 凭证


| 项                 | 处理                                      |
| ----------------- | --------------------------------------- |
| `OPENAI_API_KEY`  | 容器 env,**不进镜像、不传给前端**                   |
| `OPENAI_BASE_URL` | 同上                                      |
| 用户输入 markdown     | 不持久化,处理完即丢                              |
| CORS              | 默认同源,需要跨域时再开 `CORSMiddleware` allowlist |
| 请求体大小             | uvicorn 默认上限够用;真要限可以加中间件                |


---

## 7. 部署形态

### 本地开发(uv)

```bash
uv sync --extra web
export OPENAI_API_KEY=...
export OPENAI_BASE_URL=https://...   # 可选
uv run uvicorn server.app:app --reload --port 8011
# 浏览器打开 http://127.0.0.1:8011
```

没有 uv 时回退:`pip install -e '.[web]'` + `uvicorn server.app:app --reload --port 8011`。

### Docker

```bash
docker build -t text-to-diagrams-web .
docker run --rm -p 8011:8011 \
  -e OPENAI_API_KEY=$OPENAI_API_KEY \
  -e OPENAI_BASE_URL=$OPENAI_BASE_URL \
  text-to-diagrams-web
```

模型名 / 并发 / 超时等其他参数在 `server/app.py` 顶部以常量定义,要改请直接编辑该文件后重新 `docker compose up -d --build`。

### docker-compose

`docker-compose up -d`,从 `.env` 读凭证,自动加 `restart: unless-stopped`。

---

## 8. 未来可拓展点(本期不做)

- **SSE 流式进度**:把 `on_progress(msg)` 通过 SSE 推到前端,实时显示 "planner: 5 diagrams planned"、"render done #3 [native]: tree" 等。后端只需要把 endpoint 从 JSON 换成 `text/event-stream`。
- **结果缓存**:同一段文本不重算,Redis 存 `hash(text) -> markdown`。
- **多语言**:目前 prompt 是中英混排,前端可以加 i18n。
- **导出按钮**:把右栏完整 HTML(含 SVG)打成 zip / 单文件 HTML / PDF 下载。

