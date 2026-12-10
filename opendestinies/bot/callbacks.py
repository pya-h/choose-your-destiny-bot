"""Compact, versioned, URL-safe callback data (Telegram: max 64 bytes)."""

from __future__ import annotations

import re
from dataclasses import dataclass

VERSION = "1"
MAX_CALLBACK_BYTES = 64

_ACTION_RE = re.compile(r"[a-z_]+")
_PART_RE = re.compile(r"[A-Za-z0-9_-]+")
_SAFE_RE = re.compile(r"[A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class Callback:
    action: str
    parts: tuple[str, ...]

    @property
    def part(self) -> str:
        return self.parts[0] if self.parts else ""


def encode(action: str, *parts: str) -> str:
    if not _ACTION_RE.fullmatch(action):
        raise ValueError(f"invalid callback action: {action!r}")
    if not all(_PART_RE.fullmatch(part) for part in parts):
        raise ValueError(f"invalid callback parts: {parts!r}")
    data = ".".join((VERSION, action, *parts))
    if len(data.encode("utf-8")) > MAX_CALLBACK_BYTES:
        raise ValueError("callback data exceeds Telegram's 64-byte limit")
    return data


def decode(raw: str) -> Callback | None:
    if len(raw.encode("utf-8")) > MAX_CALLBACK_BYTES or not _SAFE_RE.fullmatch(raw):
        return None
    segments = raw.split(".")
    if len(segments) < 2 or segments[0] != VERSION:
        return None
    action, rest = segments[1], tuple(segments[2:])
    if not _ACTION_RE.fullmatch(action):
        return None
    if not all(_PART_RE.fullmatch(part) for part in rest):
        return None
    return Callback(action=action, parts=rest)
