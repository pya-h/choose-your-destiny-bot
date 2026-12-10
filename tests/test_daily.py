from __future__ import annotations

from datetime import UTC, datetime

from destinies.db.repository import Repository
from destinies.story.daily import daily_challenge
from destinies.story.genres import all_genres
from destinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    Story,
    StoryStatus,
    Tone,
)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def test_daily_challenge_stable_for_same_day() -> None:
    first = daily_challenge("2026-12-11")
    second = daily_challenge("2026-12-11")
    assert first == second


def test_daily_challenge_same_for_everyone_on_a_date() -> None:
    # no per-user seeding: purely date-seeded
    a = daily_challenge("2026-12-11")
    b = daily_challenge("2026-12-11")
    assert (a.genre, a.premise) == (b.genre, b.premise)


def test_daily_challenge_varies_across_days() -> None:
    genres = {daily_challenge(f"2026-12-{day:02d}").genre for day in range(1, 29)}
    premises = {daily_challenge(f"2026-12-{day:02d}").premise for day in range(1, 29)}
    assert len(genres) > 1
    assert len(premises) > 1


def test_daily_challenge_genre_is_builtin_and_premise_present() -> None:
    valid = {genre.value for genre in all_genres()}
    for day in range(1, 29):
        challenge = daily_challenge(f"2026-12-{day:02d}")
        assert challenge.genre in valid
        assert challenge.premise.strip()
        assert len(challenge.premise) <= 600


def _story(story_id: str, *, user_id: int = 1, turn_count: int = 0) -> Story:
    return Story(
        id=story_id,
        user_id=user_id,
        title="Daily",
        genre="mystery",
        seed=None,
        protagonist=None,
        language=Language.EN,
        pov=POV.THIRD,
        tone=Tone.BALANCED,
        difficulty=Difficulty.BALANCED,
        section_length=SectionLength.SHORT,
        status=StoryStatus.ENDED,
        synopsis="",
        codex_json='{"facts": []}',
        cover_seed=1,
        turn_count=turn_count,
        word_count=0,
        created_at=NOW,
        updated_at=NOW,
        ended_at=NOW,
    )


async def test_daily_attempt_one_per_day(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.create_story(_story("s2"))

    assert await repository.record_daily_attempt(1, "2026-12-11", "s1", created_at=NOW) is True
    assert await repository.record_daily_attempt(1, "2026-12-11", "s2", created_at=NOW) is False

    attempt = await repository.get_daily_attempt(1, "2026-12-11")
    assert attempt is not None
    assert attempt.story_id == "s1"  # first attempt wins
    assert attempt.day == "2026-12-11"
    assert attempt.user_id == 1
    assert await repository.get_daily_attempt(1, "2026-12-12") is None
    assert await repository.get_daily_attempt(2, "2026-12-11") is None


async def test_daily_attempt_per_user(repository: Repository) -> None:
    await repository.upsert_user(1, "a", "A", NOW)
    await repository.upsert_user(2, "b", "B", NOW)
    await repository.create_story(_story("s1", user_id=1))
    await repository.create_story(_story("s2", user_id=2))

    assert await repository.record_daily_attempt(1, "2026-12-11", "s1", created_at=NOW) is True
    assert await repository.record_daily_attempt(2, "2026-12-11", "s2", created_at=NOW) is True


async def test_daily_best_turns_tracks_best_daily_story(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    assert await repository.daily_best_turns(1) == 0

    await repository.create_story(_story("s1", turn_count=4))
    await repository.record_daily_attempt(1, "2026-12-10", "s1", created_at=NOW)
    await repository.create_story(_story("s2", turn_count=9))
    await repository.record_daily_attempt(1, "2026-12-11", "s2", created_at=NOW)
    await repository.create_story(_story("s3", turn_count=12))  # not a daily attempt

    assert await repository.daily_best_turns(1) == 9


async def test_daily_attempt_removed_with_user(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.record_daily_attempt(1, "2026-12-11", "s1", created_at=NOW)

    assert await repository.delete_user(1) is True
    assert await repository.get_daily_attempt(1, "2026-12-11") is None
