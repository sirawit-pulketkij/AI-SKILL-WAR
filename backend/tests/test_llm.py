import pytest
from pydantic import ValidationError

from app.config import Settings
from app.llm.base import LLMError, to_gemini_schema
from app.llm.fake import FakeProvider
from app.llm.router import LLMRouter
from app.models import ClassifyOut, ExtractOut


def test_fake_provider_refused_in_production():
    with pytest.raises(ValidationError):
        Settings(app_env="production", llm_provider="fake")


def test_gemini_schema_has_no_refs_or_anyof():
    schema = to_gemini_schema(ExtractOut)
    text = str(schema)
    assert "$ref" not in text and "anyOf" not in text
    area = schema["properties"]["areas"]["items"]
    assert area["properties"]["road"]["nullable"] is True
    assert "soi_range" in area["properties"]["kind"]["enum"]


async def test_router_falls_back_to_second_provider():
    primary, fallback = FakeProvider(), FakeProvider()
    primary.queue("ClassifyOut", LLMError("quota"))
    primary.queue("ClassifyOut", LLMError("quota"))
    fallback.name = "fake-fallback"
    fallback.queue("ClassifyOut", {"is_announcement": True, "category": "water", "agency": "กปน.", "in_bangkok_likely": True, "reason": "x"})
    out, routed = await LLMRouter(primary, fallback, 5).generate_json("s", "u", ClassifyOut)
    assert out.is_announcement and routed.fell_back and routed.provider == "fake-fallback"


async def test_router_raises_when_all_fail():
    p = FakeProvider()
    with pytest.raises(LLMError):
        await LLMRouter(p, None, 5).generate_json("s", "u", ClassifyOut)
