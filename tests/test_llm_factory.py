import pytest

from destinies.config import build_model_registry
from destinies.llm.factory import engine_config, router_config
from tests.support import settings_with


def test_router_config_comes_from_settings() -> None:
    settings = settings_with(
        llm_max_attempts=2,
        llm_backoff_base_seconds=0.25,
        llm_backoff_max_seconds=4.0,
        max_concurrent_generations=7,
    )

    config = router_config(settings)

    assert config.max_attempts == 2
    assert config.backoff_base_seconds == 0.25
    assert config.backoff_max_seconds == 4.0
    assert config.max_concurrent == 7


def test_engine_config_comes_from_settings_and_registry() -> None:
    settings = settings_with(
        gemini_api_key="x" * 16,
        context_turns=5,
        max_output_tokens=900,
    )
    registry = build_model_registry(settings)

    config = engine_config(settings, registry)

    assert config.context_turns == 5
    assert config.base_output_tokens == 900
    assert config.context_tokens == min(item.spec.context_tokens for item in registry.models)


def test_no_key_configured_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    from destinies.config import ConfigurationError, ProviderName, Settings, build_model_registry

    monkeypatch.delenv("OLLAMA_MODELS", raising=False)
    settings = Settings(
        llm_providers=[ProviderName.GEMINI],
        llm_disabled=[],
        gemini_api_key=None,
        gemini_models=["gemini-3.5-flash-lite"],
        ollama_models=[],
    )
    with pytest.raises(ConfigurationError):
        build_model_registry(settings)
