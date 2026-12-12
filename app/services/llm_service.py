import json
import logging
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    OpenAIError,
    RateLimitError,
)

from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.openai_model
        self.client = AsyncOpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None

    async def generate_structured(self, system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
        if self.client is None:
            return None

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content
        if not content:
            return None
        return json.loads(content)

    async def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        if self.client is None:
            return (
                "Live LLM summary unavailable (no OpenAI API key configured). "
                "A deterministic itinerary summary is shown below."
            )

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                temperature=0.3,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
        except OpenAIError as exc:
            if isinstance(exc, RateLimitError):
                reason = "OpenAI quota or rate limit"
            elif isinstance(exc, AuthenticationError):
                reason = "OpenAI rejected the configured API key"
            elif isinstance(exc, APITimeoutError):
                reason = "OpenAI request timed out"
            elif isinstance(exc, APIConnectionError):
                reason = "OpenAI connection failed"
            else:
                reason = "OpenAI request failed"
            logger.warning(
                "OpenAI summary generation failed (%s); using deterministic fallback.",
                type(exc).__name__,
            )
            return (
                f"Live LLM summary unavailable ({reason}). "
                "A deterministic itinerary summary is shown below."
            )
        return response.choices[0].message.content or ""
