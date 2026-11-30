"""Primary -> fallback routing. Both are live providers; there is no canned output path."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

from ..config import Settings
from .base import LLMError, LLMProvider, T, ToolExecutor, ToolRunResult, ToolSpec

log = logging.getLogger(__name__)


@dataclass
class Routed:
    value: object
    provider: str
    fell_back: bool
    errors: list[str]


class LLMRouter:
    def __init__(self, primary: LLMProvider, fallback: LLMProvider | None, timeout_s: float):
        self.primary = primary
        self.fallback = fallback
        self.timeout_s = timeout_s

    def _chain(self) -> list[LLMProvider]:
        return [p for p in (self.primary, self.fallback) if p is not None]

    async def generate_json(self, system: str, user: str, schema: type[T], temperature: float = 0.2) -> tuple[T, Routed]:
        errors: list[str] = []
        for i, provider in enumerate(self._chain()):
            for attempt in range(2 if i == 0 else 1):
                try:
                    value = await asyncio.wait_for(
                        provider.generate_json(system, user, schema, temperature), timeout=self.timeout_s
                    )
                    return value, Routed(value, provider.name, i > 0, errors)
                except (LLMError, TimeoutError) as e:
                    msg = f"{provider.name}#{attempt + 1}: {e or 'timeout'}"
                    log.warning("LLM call failed: %s", msg)
                    errors.append(msg[:300])
        raise LLMError("; ".join(errors))

    async def run_tools(
        self, system: str, user: str, tools: list[ToolSpec], execute: ToolExecutor, max_steps: int,
        should_stop: Callable[[], bool] = lambda: False, on_restart: Callable[[], None] = lambda: None,
    ) -> tuple[ToolRunResult, Routed]:
        errors: list[str] = []
        for i, provider in enumerate(self._chain()):
            if i > 0:
                on_restart()
            try:
                value = await asyncio.wait_for(
                    provider.run_tools(system, user, tools, execute, max_steps, should_stop),
                    timeout=self.timeout_s * max_steps,
                )
                return value, Routed(value, provider.name, i > 0, errors)
            except (LLMError, TimeoutError) as e:
                errors.append(f"{provider.name}: {e or 'timeout'}"[:300])
        raise LLMError("; ".join(errors))


def build_router(settings: Settings) -> LLMRouter:
    if settings.llm_provider == "fake":
        from .fake import FakeProvider  # tests only; Settings refuses this in production

        return LLMRouter(FakeProvider(), None, settings.llm_timeout_s)

    from .gemini import GeminiProvider

    primary = GeminiProvider(
        settings.gemini_api_key, settings.gemini_model, settings.gemini_base_url,
        settings.llm_timeout_s, settings.gemini_thinking_budget,
    )
    fallback: LLMProvider | None = None
    if settings.fallback_provider == "gemini" and settings.fallback_model:
        fallback = GeminiProvider(
            settings.fallback_api_key or settings.gemini_api_key, settings.fallback_model,
            settings.gemini_base_url, settings.llm_timeout_s, settings.gemini_thinking_budget,
        )
    elif settings.fallback_provider == "openai":
        from .openai_compat import OpenAICompatProvider

        fallback = OpenAICompatProvider(
            settings.fallback_api_key, settings.fallback_model, settings.fallback_base_url, settings.llm_timeout_s
        )
    return LLMRouter(primary, fallback, settings.llm_timeout_s)
