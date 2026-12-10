"""Shared test builders for provider specs and registries."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import SecretStr

from opendestinies.config import (
    ModelRegistry,
    ProviderSpec,
    RegisteredModel,
    Settings,
)
from opendestinies.story.models import ProviderModel


def settings_with(**overrides: object) -> Settings:
    # model_validate skips env sources, so tests never read a developer's .env
    return Settings.model_validate(overrides)


def provider_spec(
    name: str,
    *,
    rpm: int = 0,
    rpd: int = 0,
    tpm: int = 0,
    context_tokens: int = 8_000,
    supports_models_endpoint: bool = True,
) -> ProviderSpec:
    return ProviderSpec(
        name=name,
        base_url=f"https://{name}.test/v1",
        api_key=SecretStr("test-key"),
        api_key_env="TEST_API_KEY",
        context_tokens=context_tokens,
        rpm=rpm,
        rpd=rpd,
        tpm=tpm,
        max_output_tokens=100,
        supports_models_endpoint=supports_models_endpoint,
    )


def registry_of(specs: Mapping[str, ProviderSpec]) -> ModelRegistry:
    return ModelRegistry(
        tuple(
            RegisteredModel(ProviderModel(name, f"{name}-model"), spec)
            for name, spec in specs.items()
        )
    )
