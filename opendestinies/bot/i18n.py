"""Typed translation loading with key-parity and English fallback."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import cast

from opendestinies.story.models import Language

_ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "i18n"


@dataclass(frozen=True, slots=True)
class Translator:
    language: Language
    strings: Mapping[str, str]
    fallback: Mapping[str, str]

    @property
    def rtl(self) -> bool:
        return self.language.is_rtl

    @property
    def direction(self) -> str:
        return "rtl" if self.rtl else "ltr"

    def t(self, key: str, **params: object) -> str:
        template = self.strings.get(key) or self.fallback.get(key) or key
        if not params:
            return template
        safe = {name: str(value) for name, value in params.items()}
        try:
            return template.format(**safe)
        except (KeyError, IndexError, ValueError):
            return template


@cache
def _read(language_value: str) -> Mapping[str, str]:
    path = _ASSETS_DIR / f"{language_value}.json"
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"i18n file {path} is not a JSON object")
    document = cast("dict[str, object]", raw)
    return {key: value for key, value in document.items() if isinstance(value, str)}


def available_keys() -> frozenset[str]:
    return frozenset(_read(Language.EN.value))


def translator_for(language: Language) -> Translator:
    return Translator(
        language=language,
        strings=_read(language.value),
        fallback=_read(Language.EN.value),
    )
