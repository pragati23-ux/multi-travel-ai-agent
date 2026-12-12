import httpx
import pytest
from openai import RateLimitError

from app.config import Settings
from app.services.llm_service import LLMService


@pytest.mark.asyncio
async def test_missing_openai_key_uses_explicit_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm_service.get_settings",
        lambda: Settings(_env_file=None, openai_api_key=""),
    )

    summary = await LLMService().generate_text("system", "trip")

    assert "no OpenAI API key configured" in summary


@pytest.mark.asyncio
async def test_openai_quota_error_returns_fallback_without_aborting_itinerary(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm_service.get_settings",
        lambda: Settings(_env_file=None, openai_api_key="test-key"),
    )
    service = LLMService()
    assert service.client is not None
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    response = httpx.Response(429, request=request, json={"error": "quota"})
    error = RateLimitError(
        "quota exhausted",
        response=response,
        body={"error": {"code": "insufficient_quota"}},
    )

    async def fail_request(*_args, **_kwargs):
        _ = (_args, _kwargs)
        raise error

    monkeypatch.setattr(service.client.chat.completions, "create", fail_request)

    summary = await service.generate_text("system", "trip")

    assert "OpenAI quota or rate limit" in summary
    assert "deterministic itinerary summary" in summary
