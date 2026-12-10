"""Helpers shared by the test suite."""

from __future__ import annotations

from opendestinies.config import Settings


def settings_with(**overrides: object) -> Settings:
    # model_validate skips env sources, so tests never read a developer's .env
    return Settings.model_validate(overrides)
