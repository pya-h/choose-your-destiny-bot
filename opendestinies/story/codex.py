"""Codex derivation from accumulated per-turn canon facts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from opendestinies.story.context import facts_from_codex
from opendestinies.story.models import Story

_PROTAGONIST = "protagonist"

_CHARACTER_WORDS = (
    "named",
    "called",
    "named",
    "named",
    "named",
    "character",
    "stranger",
    "king",
    "queen",
    "prince",
    "princess",
    "captain",
    "doctor",
    "professor",
    "friend",
    "brother",
    "sister",
    "mother",
    "father",
    "mentor",
    "rival",
    "villain",
    "narrator",
)
_PLACE_WORDS = (
    "city",
    "town",
    "village",
    "street",
    "door",
    "room",
    "harbour",
    "harbor",
    "pier",
    "station",
    "school",
    "house",
    "hotel",
    "forest",
    "island",
    "mountain",
    "sea",
    "river",
    "castle",
    "temple",
    "shop",
    "district",
    "mansion",
    "library",
    "hospital",
    "prison",
    "island",
    "planet",
    "ship",
    "train",
)
_ITEM_WORDS = (
    "key",
    "sword",
    "book",
    "letter",
    "stone",
    "staff",
    "phone",
    "gun",
    "knife",
    "lantern",
    "map",
    "coin",
    "ring",
    "scroll",
    "potion",
    "artifact",
    "weapon",
    "instrument",
    "document",
    "device",
    "codex",
    "ticket",
    "coin",
    "diary",
    "photograph",
    "camera",
    "compass",
    "amulet",
)
_PROMISE_WORDS = (
    "promise",
    "vow",
    "oath",
    "swore",
    "promised",
    "swear",
    "pledge",
    "promises",
    "vowed",
    "bargain",
    "deal",
    "secret",
    "pledged",
)

_PROPER_NOUN = re.compile(r"\b[A-Z][a-zA-Z'-]{1,}\b")


@dataclass(slots=True)
class CodexReport:
    protagonist: str = ""
    characters: list[str] = field(default_factory=list[str])
    places: list[str] = field(default_factory=list[str])
    items: list[str] = field(default_factory=list[str])
    promises: list[str] = field(default_factory=list[str])
    facts: list[str] = field(default_factory=list[str])


def _match(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in words)


def derive_codex_report(story: Story) -> CodexReport:
    facts = list(facts_from_codex(story.codex_json))
    report = CodexReport(protagonist=story.protagonist or "", facts=list(facts))
    characters: list[str] = []
    places: list[str] = []
    items: list[str] = []
    promises: list[str] = []
    for fact in facts:
        if _match(fact, _PROMISE_WORDS):
            promises.append(fact)
        elif _match(fact, _ITEM_WORDS):
            items.append(fact)
        elif _match(fact, _PLACE_WORDS):
            places.append(fact)
        elif _match(fact, _CHARACTER_WORDS):
            characters.append(fact)
        for name in _PROPER_NOUN.findall(fact):
            if name in {"I", "The", "A", "An", "Mara"} and name != story.protagonist:
                pass
            if name not in characters and name != story.protagonist:
                characters.append(name)
    report.characters = characters
    report.places = places
    report.items = items
    report.promises = promises
    return report


def render_codex(translator_labels: dict[str, str], story: Story) -> str:
    report = derive_codex_report(story)
    lines = [translator_labels.get("title", "Codex")]
    if report.protagonist:
        lines.append(f"{translator_labels.get('protagonist', 'Protagonist')}: {report.protagonist}")
    sections = (
        ("characters", report.characters),
        ("places", report.places),
        ("items", report.items),
        ("promises", report.promises),
        ("facts", report.facts),
    )
    for key, entries in sections:
        if not entries:
            continue
        lines.append("")
        lines.append(translator_labels.get(key, key.title()))
        lines.extend(f"• {entry}" for entry in entries[:20])
    if len(lines) == 1:
        lines.append(translator_labels.get("empty", "Nothing learned yet."))
    return "\n".join(lines)
