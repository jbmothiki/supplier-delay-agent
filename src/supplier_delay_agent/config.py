"""Environment-based configuration and construction of the configured LLM."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from langchain_core.language_models.chat_models import BaseChatModel


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    api_key: str | None

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> "LLMSettings":
        values = os.environ if environment is None else environment
        provider = values.get("LLM_PROVIDER", "openai").strip().lower()
        model = values.get("LLM_MODEL", "gpt-4o-mini").strip()
        api_key = values.get("OPENAI_API_KEY", "").strip() or None
        if not provider:
            raise ValueError("LLM_PROVIDER must not be blank")
        if not model:
            raise ValueError("LLM_MODEL must not be blank")
        return cls(provider=provider, model=model, api_key=api_key)


def create_chat_model(settings: LLMSettings) -> BaseChatModel:
    """Create the configured provider model without coupling it to extraction."""
    if settings.provider != "openai":
        raise ValueError(f"unsupported LLM provider: {settings.provider}")
    if not settings.api_key:
        raise ValueError("OPENAI_API_KEY must be configured")

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=settings.model, api_key=settings.api_key)
