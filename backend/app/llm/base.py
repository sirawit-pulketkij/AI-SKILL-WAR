from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class LLMError(Exception):
    """Any provider failure: network, timeout, quota, unparseable output."""


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema (object)


@dataclass
class ToolCallLog:
    name: str
    args: dict[str, Any]
    result: dict[str, Any]


@dataclass
class ToolRunResult:
    final_text: str
    calls: list[ToolCallLog] = field(default_factory=list)
    stopped_by: str = "model"  # model | max_steps | executor


class LLMProvider(Protocol):
    name: str

    async def generate_json(self, system: str, user: str, schema: type[T], temperature: float = 0.2) -> T: ...

    async def run_tools(
        self, system: str, user: str, tools: list[ToolSpec], execute: ToolExecutor, max_steps: int,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> ToolRunResult: ...


def to_gemini_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema -> the OpenAPI subset Gemini's responseSchema accepts (no $ref, no anyOf-null)."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})

    def conv(node: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in node:
            return conv(defs[node["$ref"].split("/")[-1]])
        if "anyOf" in node:
            options = [o for o in node["anyOf"] if o.get("type") != "null"]
            out = conv(options[0]) if len(options) == 1 else {"type": "string"}
            if len(options) < len(node["anyOf"]):
                out["nullable"] = True
            if "description" in node:
                out["description"] = node["description"]
            return out
        out: dict[str, Any] = {}
        t = node.get("type")
        if "enum" in node:
            out = {"type": "string", "enum": [str(v) for v in node["enum"]]}
        elif "const" in node:
            out = {"type": "string", "enum": [str(node["const"])]}
        elif t == "object":
            props = {k: conv(v) for k, v in node.get("properties", {}).items()}
            out = {"type": "object", "properties": props}
            req = node.get("required") or list(props)
            out["required"] = [k for k in req if k in props]
            out["propertyOrdering"] = list(props)
        elif t == "array":
            out = {"type": "array", "items": conv(node.get("items", {"type": "string"}))}
        elif t in ("string", "integer", "number", "boolean"):
            out = {"type": t}
        else:
            out = {"type": "string"}
        if "description" in node:
            out["description"] = node["description"]
        return out

    return conv(raw)
