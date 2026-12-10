"""Development-only seed data for manual testing and smoke runs."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from opendestinies.db.repository import Repository
from opendestinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    Story,
    StoryStatus,
    Tone,
    TurnKind,
)
from opendestinies.timeutil import utc_now

_OPENING = (
    "Mara had counted the lanterns twice before the storm reached the harbour. "
    "The third count came back short."
)


async def seed_demo(
    repository: Repository, *, user_id: int = 1, now: datetime | None = None
) -> Story:
    timestamp = now or utc_now()
    await repository.upsert_user(user_id, f"demo{user_id}", "Demo", timestamp)
    story = Story(
        id=uuid4().hex,
        user_id=user_id,
        title="The Lantern Coast",
        genre="mystery",
        seed=None,
        protagonist="Mara",
        language=Language.EN,
        pov=POV.FIRST,
        tone=Tone.MYSTERIOUS,
        difficulty=Difficulty.BALANCED,
        section_length=SectionLength.SHORT,
        status=StoryStatus.ACTIVE,
        synopsis="A storm approaches while a lantern keeper counts her lights.",
        codex_json="{}",
        cover_seed=7,
        turn_count=1,
        word_count=len(_OPENING.split()),
        created_at=timestamp,
        updated_at=timestamp,
        ended_at=None,
    )
    await repository.create_story(story)
    await repository.append_turn(story.id, 1, TurnKind.OPENING, _OPENING, None, timestamp)
    return story
