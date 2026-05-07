"""总结图的 design token 与字体栈。

设计取舍:
- 与 17 种图共享"纸面色调"(paper #f5f4ed / ink #1f1f1c)以保持视觉一致,
  但 token 表是**独立的**,不复用 style/tokens.py:
  - 那套 token 是给 SVG renderer 看的(brand / up / down 等业务语义)
  - 这套 token 是 HTML/CSS 层(--bg-page / --positive-bg / --c-cat-1 等),
    包含语义色 4 档 + 分类色 4 档 + 字号阶梯,跟 17 种图模式互不影响
- 所有颜色硬编码,不依赖外部 CSS 变量。standalone HTML 离开任何环境都能打开。
- 4 档语义色 / 4 种分类色由设计指南决定,改这里 = 改全部总结图。
"""

from __future__ import annotations

# ---------- 颜色 token(全部硬编码)----------

# 中性色 —— 与 server/static/style.css 的 --bg / --ink 系列对齐,保持视觉延续
TOKENS_BASE: dict[str, str] = {
    "bg-page": "#f5f4ed",
    "bg-card": "#ffffff",
    "bg-secondary": "#ebeae0",
    "text-primary": "#1f1f1c",
    "text-secondary": "#5a574c",
    "text-tertiary": "#8a8678",
    "border-tertiary": "rgba(31, 31, 28, 0.12)",
    "border-secondary": "rgba(31, 31, 28, 0.28)",
}

# 语义色 4 档(positive / warning / danger / info)—— 状态判断专用
TOKENS_SEMANTIC: dict[str, str] = {
    "positive-bg": "#eaf3de",
    "positive-text": "#3b6d11",
    "positive-border": "#7aa84a",
    "warning-bg": "#faeeda",
    "warning-text": "#854f0b",
    "warning-border": "#ba7517",
    "danger-bg": "#fcebeb",
    "danger-text": "#a32d2d",
    "danger-border": "#d85a30",
    "info-bg": "#eef2f7",
    "info-text": "#1B365D",
    "info-border": "#1f4f8a",
}

# 分类色 4 种(cat-1..cat-4)—— 角色 / 实体追踪专用
# 每个 cat 都给齐 bg / border / text / text-dark,渲染器按需取
TOKENS_CATEGORY: dict[str, dict[str, str]] = {
    "cat-1": {  # 紫
        "bg": "#ecebf8",
        "border": "#7f77dd",
        "text": "#48409c",
        "text-dark": "#241e6b",
    },
    "cat-2": {  # 青绿
        "bg": "#e1f5ee",
        "border": "#1d9e75",
        "text": "#0f6e56",
        "text-dark": "#04342c",
    },
    "cat-3": {  # 珊瑚
        "bg": "#faece7",
        "border": "#d85a30",
        "text": "#993c1d",
        "text-dark": "#4a1b0c",
    },
    "cat-4": {  # 琥珀
        "bg": "#faeeda",
        "border": "#ba7517",
        "text": "#854f0b",
        "text-dark": "#412402",
    },
}


# ---------- 字体栈 ----------

FONT_FAMILY = (
    '-apple-system, BlinkMacSystemFont, "Helvetica Neue", '
    '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif'
)


# ---------- 字号 / 间距阶梯(只用这几档,严禁随手新增)----------

# 字号 4 档(对应设计指南 §3)
FONT_SIZES: dict[str, str] = {
    "page-title": "20px",
    "block-title": "16px",
    "card-title": "14px",
    "body": "13px",
    "small": "12px",
    "label": "11px",  # 大写小标签
}


def category_color(cat: str, role: str) -> str:
    """取分类色具体 hex。

    参数:
        cat: 'cat-1' / 'cat-2' / 'cat-3' / 'cat-4'
        role: 'bg' / 'border' / 'text' / 'text-dark'
    """
    return TOKENS_CATEGORY[cat][role]


def render_root_css() -> str:
    """生成 standalone HTML 顶部 `<style>:root { ... }</style>` 里的所有 token 声明。

    所有渲染器只引用这里声明的 var(--xxx),保证改 token = 改全图。
    """
    parts: list[str] = ["  /* 中性色 */"]
    for k, v in TOKENS_BASE.items():
        parts.append(f"  --{k}: {v};")
    parts.append("")
    parts.append("  /* 语义色(状态判断)*/")
    for k, v in TOKENS_SEMANTIC.items():
        parts.append(f"  --{k}: {v};")
    parts.append("")
    parts.append("  /* 分类色(实体追踪)*/")
    for cat, roles in TOKENS_CATEGORY.items():
        for role, hex_value in roles.items():
            parts.append(f"  --{cat}-{role}: {hex_value};")
    parts.append("")
    parts.append("  /* 字号 */")
    for k, v in FONT_SIZES.items():
        parts.append(f"  --fs-{k}: {v};")
    return "\n".join(parts)
