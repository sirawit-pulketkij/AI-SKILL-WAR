"""Gemini via REST (generativelanguage v1beta): structured JSON output and a manual function-calling loop."""

import json
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import ValidationError

from .base import LLMError, T, ToolCallLog, ToolExecutor, ToolRunResult, ToolSpec, to_gemini_schema


class GeminiProvider:
    def __init__(self, api_key: str, model: str, base_url: str, timeout_s: float, thinking_budget: int | None = None):
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self.name = f"gemini:{model}"
        self._model = model
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._headers = {"x-goog-api-key": api_key, "content-type": "application/json"}
        self._timeout = timeout_s
        self._thinking_budget = thinking_budget
        # Gemini 3+ is tuned for its default temperature; lowering it can cause loops in tool use.
        self._set_temperature = model.startswith(("gemini-2", "gemma"))

    def _generation_config(self, extra: dict[str, Any]) -> dict[str, Any]:
        cfg = dict(extra)
        if not self._set_temperature:
            cfg.pop("temperature", None)
        if self._thinking_budget is not None:
            cfg["thinkingConfig"] = {"thinkingBudget": self._thinking_budget}
        return cfg

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(self._url, headers=self._headers, json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"{self.name} network error: {type(e).__name__}") from e
        if r.status_code != 200:
            raise LLMError(f"{self.name} HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        if not data.get("candidates"):
            raise LLMError(f"{self.name} returned no candidates: {json.dumps(data)[:300]}")
        return data

    async def generate_json(self, system: str, user: str, schema: type[T], temperature: float = 0.2) -> T:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": self._generation_config({
                "temperature": temperature,
                "responseMimeType": "application/json",
                "responseSchema": to_gemini_schema(schema),
            }),
        }
        data = await self._post(body)
        parts = data["candidates"][0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            raise LLMError(f"{self.name} output failed schema {schema.__name__}: {e.errors()[:3]}") from e

    async def run_tools(
        self, system: str, user: str, tools: list[ToolSpec], execute: ToolExecutor, max_steps: int,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> ToolRunResult:
        contents: list[dict[str, Any]] = [{"role": "user", "parts": [{"text": user}]}]
        decls = [{"name": t.name, "description": t.description, "parameters": t.parameters} for t in tools]
        result = ToolRunResult(final_text="")
        for _ in range(max_steps):
            data = await self._post({
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": contents,
                "tools": [{"functionDeclarations": decls}],
                "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
                "generationConfig": self._generation_config({"temperature": 0.1}),
            })
            content = data["candidates"][0].get("content") or {"role": "model", "parts": []}
            content.setdefault("role", "model")
            contents.append(content)  # echo back verbatim, thought signatures included
            calls = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
            if not calls:
                result.final_text = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
                return result
            responses = []
            for call in calls:
                args = call.get("args") or {}
                out = await execute(call["name"], args)
                result.calls.append(ToolCallLog(call["name"], args, out))
                responses.append({"functionResponse": {"name": call["name"], "response": out}})
            contents.append({"role": "user", "parts": responses})
            if should_stop():
                result.stopped_by = "executor"
                return result
        result.stopped_by = "max_steps"
        return result
