"""设计 token 与字体栈。MVP 阶段硬编码默认值,不解析 style.md。

每个 Style 实例对应一套皮肤;后续要支持 from_markdown(path) 时再加 parser。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 与原 skill style.md 的 Active tokens 表一致
DEFAULT_TOKENS: dict[str, str] = {
    "paper": "#f5f4ed",
    "ivory": "#faf9f5",
    "near-black": "#141413",
    "olive": "#504e49",
    "stone": "#6b6a64",
    "light-stone": "#b8b7b0",
    "mist": "#d4d3cd",
    "border": "#e8e6dc",
    "brand": "#1B365D",
    "brand-tint": "#EEF2F7",
    "up": "#1B365D",
    "down": "#6b6a64",
}

DEFAULT_SERIF = (
    'Charter, Georgia, Palatino, "TsangerJinKai02", '
    '"Source Han Serif SC", "Noto Serif CJK SC", "Songti SC", serif'
)

DEFAULT_MONO = (
    '"JetBrains Mono", "SF Mono", Consolas, '
    '"TsangerJinKai02", "Source Han Serif SC", monospace'
)


@dataclass
class Style:
    """颜色与字体的 single source of truth。

    渲染器把 tokens 注入到 LLM prompt,LLM 在生成 SVG 时直接用对应 hex 值。
    """

    tokens: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TOKENS))
    serif: str = DEFAULT_SERIF
    mono: str = DEFAULT_MONO

    @classmethod
    def default(cls) -> Style:
        return cls()

    def __getitem__(self, key: str) -> str:
        return self.tokens[key]

    def to_prompt_block(self) -> str:
        """渲染成 prompt 里给 LLM 看的 token 表。"""
        rows = "\n".join(f"  {k}: {v}" for k, v in self.tokens.items())
        return f"COLOR TOKENS (use these exact hex values):\n{rows}\n\nFONT FAMILIES:\n  serif: {self.serif}\n  mono:  {self.mono}\n"
