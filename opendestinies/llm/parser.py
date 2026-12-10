"""Streaming detector and validator for the hidden meta trailer."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, Field, ValidationError, field_validator

_OPEN = "[[DESTINY_META]]"
_CLOSE = "[[/DESTINY_META]]"
_MAX_META_CHARS = 8_000
_MAX_FACT_LENGTH = 200
_MAX_SYNOPSIS_LENGTH = 2_000
_MAX_REASON_LENGTH = 500
_MAX_CHAPTER_LENGTH = 120
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


class MetaStatus(StrEnum):
    ONGOING = "ongoing"
    INVALID = "invalid"
    ENDED = "ended"
    GAME_OVER = "game_over"


class DestinyMeta(BaseModel):
    status: MetaStatus = MetaStatus.ONGOING
    synopsis: str = ""
    facts: list[str] = Field(default_factory=list)
    chapter: str | None = None
    reason: str | None = None

    @field_validator("facts")
    @classmethod
    def _limit_facts(cls, value: list[str]) -> list[str]:
        cleaned = [fact.strip()[:_MAX_FACT_LENGTH] for fact in value]
        return [fact for fact in cleaned if fact][:5]

    @field_validator("synopsis")
    @classmethod
    def _cap_synopsis(cls, value: str) -> str:
        return value[:_MAX_SYNOPSIS_LENGTH]

    @field_validator("chapter")
    @classmethod
    def _cap_chapter(cls, value: str | None) -> str | None:
        return None if value is None or not value.strip() else value[:_MAX_CHAPTER_LENGTH]

    @field_validator("reason")
    @classmethod
    def _cap_reason(cls, value: str | None) -> str | None:
        return None if value is None or not value.strip() else value[:_MAX_REASON_LENGTH]


@dataclass(frozen=True, slots=True)
class ParsedSection:
    prose: str
    meta: DestinyMeta
    had_marker: bool


class MetaParser:
    """Feeds raw provider chunks and emits only prose safe to show immediately."""

    def __init__(self) -> None:
        self._pending: str = ""
        self._emitted: list[str] = []
        self._meta_chunks: list[str] = []
        self._in_meta = False
        self._saw_open = False
        self._result: ParsedSection | None = None

    def feed(self, chunk: str) -> str:
        if self._result is not None:
            return ""
        if not chunk:
            return ""
        if self._in_meta:
            self._meta_chunks.append(chunk[:_MAX_META_CHARS])
            return ""

        text = self._pending + chunk
        marker = text.find(_OPEN)
        if marker >= 0:
            self._emitted.append(text[:marker])
            self._meta_chunks.append(text[marker + len(_OPEN) :][:_MAX_META_CHARS])
            self._in_meta = True
            self._saw_open = True
            self._pending = ""
            return text[:marker]

        hold = len(_OPEN) - 1
        if len(text) <= hold:
            self._pending = text
            return ""
        self._pending = text[-hold:]
        visible = text[:-hold]
        self._emitted.append(visible)
        return visible

    def finalize(self) -> ParsedSection:
        if self._result is None:
            raw = "".join(self._meta_chunks)[:_MAX_META_CHARS]
            if self._in_meta:
                closing = raw.find(_CLOSE)
                if closing >= 0:
                    raw = raw[:closing]
            visible = "" if self._in_meta else self._pending
            self._result = ParsedSection(
                prose="".join((*self._emitted, visible)).strip(),
                meta=_parse_meta(raw) if self._saw_open else DestinyMeta(),
                had_marker=self._saw_open,
            )
        return self._result


def parse_section(text: str) -> ParsedSection:
    parser = MetaParser()
    parser.feed(text)
    return parser.finalize()


def _parse_meta(raw: str) -> DestinyMeta:
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = candidate.removeprefix("```json").removeprefix("```")
        candidate = candidate.removesuffix("```").strip()
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start < 0 or end <= start:
        return DestinyMeta()
    try:
        document: object = json.loads(_TRAILING_COMMA.sub(r"\1", candidate[start : end + 1]))
    except (ValueError, TypeError):
        return DestinyMeta()
    if not isinstance(document, dict):
        return DestinyMeta()
    try:
        return DestinyMeta.model_validate(document)
    except ValidationError:
        return DestinyMeta()
