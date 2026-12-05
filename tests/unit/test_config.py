import pytest

from supplier_delay_agent.config import (
    LLMSettings,
    create_chat_model,
)


def test_settings_are_read_from_environment_mapping() -> None:
    settings = LLMSettings.from_environment(
        {
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "test-model",
            "OPENAI_API_KEY": "test-key",
        }
    )

    assert settings.provider == "openai"
    assert settings.model == "test-model"
    assert settings.api_key == "test-key"


def test_settings_default_provider_and_model_without_api_key() -> None:
    settings = LLMSettings.from_environment({})

    assert settings.provider == "openai"
    assert settings.model == "gpt-4o-mini"
    assert settings.api_key is None


def test_unsupported_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported LLM provider"):
        create_chat_model(
            LLMSettings(provider="unknown", model="test-model", api_key="test-key")
        )


def test_missing_api_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        create_chat_model(
            LLMSettings(provider="openai", model="test-model", api_key=None)
        )
