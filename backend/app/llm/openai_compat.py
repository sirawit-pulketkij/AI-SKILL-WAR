"""Second live provider for fallback: any OpenAI-compatible chat-completions endpoint."""

import json
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import ValidationError

from .base import LLMError, T, ToolCallLog, ToolExecutor, ToolRunResult, ToolSpec


class OpenAICompatProvider:
    def __init__(self, api_key: str, model: str, base_url: str, timeout_s: float):
        if not (api_key and base_url):
            raise LLMError("FALLBACK_API_KEY and FALLBACK_BASE_URL are required for the OpenAI-compatible fallback")
        self.name = f"openai:{model}"
        self._model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._headers = {"authorization": f"Bearer {api_key}", "content-type": "application/json"}
        self._timeout = timeout_s

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(self._url, headers=self._headers, json={"model": self._model, **body})
        except httpx.HTTPError as e:
            raise LLMError(f"{self.name} network error: {type(e).__name__}") from e
        if r.status_code != 200:
            raise LLMError(f"{self.name} HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    async def generate_json(self, system: str, user: str, schema: type[T], temperature: float = 0.2) -> T:
        data = await self._post({
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system + "\n\nReturn only JSON matching this schema:\n"
                 + json.dumps(schema.model_json_schema(), ensure_ascii=False)},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        })
        text = data["choices"][0]["message"].get("content") or ""
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            raise LLMError(f"{self.name} output failed schema {schema.__name__}: {e.errors()[:3]}") from e

    async def run_tools(
        self, system: str, user: str, tools: list[ToolSpec], execute: ToolExecutor, max_steps: int,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> ToolRunResult:
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        specs = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}} for t in tools]
        result = ToolRunResult(final_text="")
        for _ in range(max_steps):
            data = await self._post({"temperature": 0.1, "messages": messages, "tools": specs})
            msg = data["choices"][0]["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                result.final_text = msg.get("content") or ""
                return result
            for call in calls:
                args = json.loads(call["function"].get("arguments") or "{}")
                out = await execute(call["function"]["name"], args)
                result.calls.append(ToolCallLog(call["function"]["name"], args, out))
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(out, ensure_ascii=False)})
            if should_stop():
                result.stopped_by = "executor"
                return result
        result.stopped_by = "max_steps"
        return result
