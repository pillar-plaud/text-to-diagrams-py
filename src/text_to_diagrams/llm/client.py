"""AsyncOpenAI 的薄封装。

负责:
- 统一的超时 / 重试配置
- 结构化输出(JSON schema, non-strict)与纯文本输出的两条调用路径
- token usage 聚合
"""

from __future__ import annotations

import json
import logging
from typing import TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from text_to_diagrams.models import TokenUsage

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger(__name__)


class LLMClient:
    """薄封装,持有一个 AsyncOpenAI 实例 + 统一配置。"""

    def __init__(
        self,
        *,
        timeout: float = 60.0,
        max_retries: int = 3,
    ) -> None:
        # api_key / base_url 由 AsyncOpenAI 自己从 OPENAI_API_KEY / OPENAI_BASE_URL env 读取
        self._client = AsyncOpenAI(
            timeout=timeout,
            max_retries=max_retries,
        )

    async def structured(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema_model: type[T],
        temperature: float = 0.3,
    ) -> tuple[T, TokenUsage]:
        """结构化输出:让 LLM 按 schema 返回 JSON,自己用 Pydantic 校验。

        用 response_format=json_schema + strict=False(strict 模式不接受 dict[str,Any]
        这类 free-form 字段,而我们的 DiagramSpec.content 就是 free-form)。
        在系统消息里追加完整 schema 描述以最大化遵从性。
        """
        schema = schema_model.model_json_schema()
        schema_str = json.dumps(schema, ensure_ascii=False, indent=2)
        system_with_schema = (
            system
            + "\n\n# JSON Schema(必须严格按此结构返回)\n\n```json\n"
            + schema_str
            + "\n```\n"
        )

        resp = await self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_with_schema},
                {"role": "user", "content": user},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": schema_model.__name__,
                    "schema": schema,
                    "strict": False,
                },
            },
            temperature=temperature,
        )
        content = resp.choices[0].message.content or ""
        if not content:
            raise RuntimeError("LLM returned empty content")
        try:
            obj = json.loads(content)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"LLM 返回的不是合法 JSON: {e}\n--- raw ---\n{content[:500]}") from e
        try:
            parsed = schema_model.model_validate(obj)
        except ValidationError as e:
            raise RuntimeError(f"LLM 返回的 JSON 不符合 schema: {e}") from e
        usage = self._extract_usage(resp)
        return parsed, usage

    async def text(
        self,
        *,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.4,
    ) -> tuple[str, TokenUsage]:
        """纯文本输出。用于 SVG 渲染等无固定 JSON schema 的场景。"""
        resp = await self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
        )
        content = resp.choices[0].message.content or ""
        usage = self._extract_usage(resp)
        return content, usage

    @staticmethod
    def _extract_usage(resp) -> TokenUsage:  # type: ignore[no-untyped-def]
        u = resp.usage
        if u is None:
            return TokenUsage()
        cached = 0
        details = getattr(u, "prompt_tokens_details", None)
        if details is not None:
            cached = getattr(details, "cached_tokens", 0) or 0
        return TokenUsage(
            prompt_tokens=u.prompt_tokens or 0,
            completion_tokens=u.completion_tokens or 0,
            cached_prompt_tokens=cached,
        )

    async def aclose(self) -> None:
        await self._client.close()
