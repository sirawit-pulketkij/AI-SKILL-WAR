"""Scripted provider for tests ONLY. Settings refuses LLM_PROVIDER=fake when APP_ENV=production."""

from collections.abc import Callable
from typing import Any

from .base import LLMError, T, ToolCallLog, ToolExecutor, ToolRunResult, ToolSpec


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self.json_responses: dict[str, list[Any]] = {}
        self.tool_script: list[tuple[str, dict[str, Any]]] = []
        self.calls: list[str] = []

    def queue(self, schema_name: str, value: Any) -> None:
        self.json_responses.setdefault(schema_name, []).append(value)

    async def generate_json(self, system: str, user: str, schema: type[T], temperature: float = 0.2) -> T:
        self.calls.append(schema.__name__)
        queue = self.json_responses.get(schema.__name__)
        if not queue:
            raise LLMError(f"fake: no response queued for {schema.__name__}")
        value = queue.pop(0)
        if isinstance(value, Exception):
            raise value
        return schema.model_validate(value)

    async def run_tools(
        self, system: str, user: str, tools: list[ToolSpec], execute: ToolExecutor, max_steps: int,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> ToolRunResult:
        self.calls.append("run_tools")
        result = ToolRunResult(final_text="done")
        for name, args in self.tool_script[:max_steps]:
            out = await execute(name, args)
            result.calls.append(ToolCallLog(name, args, out))
            if should_stop():
                result.stopped_by = "executor"
                break
        return result
