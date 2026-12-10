"""Daily seeded challenge: same genre/premise for everyone on a given date."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

from destinies.story.genres import all_genres

_DAILY_PREMISES: tuple[str, ...] = (
    "A letter arrives addressed to someone who died yesterday.",
    "The harbor lights blink out one by one, but ships keep arriving.",
    "A locked room holds no trace of anyone but you.",
    "Every mirror shows the room from a slightly later moment.",
    "A child draws maps of a city that will exist in one hundred years.",
    "A traveler sells memories you have never lived.",
    "The moon shrinks by a kilometer each night.",
    "A stranger claims to know your next choice before you make it.",
    "The last bakery in town only opens at midnight.",
    "An old photograph shows your face wearing a stranger's coat.",
    "A storm traps a guest house, and one phone call names your name.",
    "A diary writes itself, one page ahead of events.",
    "A market opens at dusk where nothing has a price, only names.",
    "The town library contains one book nobody has ever checked out.",
    "A key fits a door that appears in every building.",
    "A radio broadcast plays a description of your current room.",
)

_MAX_PREMISE_LENGTH = 600


@dataclass(frozen=True, slots=True)
class DailyChallenge:
    day: str
    genre: str
    premise: str


def daily_challenge(day: str) -> DailyChallenge:
    """Date-seeded challenge; identical for every player on the same UTC day."""
    digest = hashlib.sha256(day.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))
    genre = rng.choice(list(all_genres()))
    premise = rng.choice(_DAILY_PREMISES)
    return DailyChallenge(day=day, genre=genre.value, premise=premise[:_MAX_PREMISE_LENGTH])
