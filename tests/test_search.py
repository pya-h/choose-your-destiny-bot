from __future__ import annotations

from datetime import UTC, datetime

import pytest

from destinies.db.repository import Repository, _fts_query  # pyright: ignore[reportPrivateUsage]
from destinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    Story,
    StoryStatus,
    Tone,
    TurnKind,
)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def _story(story_id: str, *, user_id: int = 1, title: str = "A Story") -> Story:
    return Story(
        id=story_id,
        user_id=user_id,
        title=title,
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
        turn_count=0,
        word_count=0,
        created_at=NOW,
        updated_at=NOW,
        ended_at=NOW,
    )


def test_fts_query_builds_safe_match() -> None:
    assert _fts_query("hello world") == '"hello" "world"'
    assert _fts_query("  ") is None
    assert _fts_query("((( OR NEAR") == '"OR" "NEAR"'  # keywords are literal inside quotes
    assert _fts_query('a "quoted" phrase') == '"a" "quoted" "phrase"'
    assert _fts_query("café au lait") == '"café" "au" "lait"'


async def test_search_finds_narrator_and_opening(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1", title="The Harbour Key"))
    await repository.append_turn("s1", 1, TurnKind.OPENING, "Rain fell on the harbour.", None, NOW)
    await repository.append_turn("s1", 2, TurnKind.ACTION, "I look for harbour clues", None, NOW)
    await repository.append_turn(
        "s1", 3, TurnKind.NARRATOR, "The harbour wakes at dawn.", None, NOW
    )
    await repository.append_turn(
        "s1", 4, TurnKind.NARRATOR, "A quiet room holds secrets.", None, NOW
    )

    results = await repository.search(1, "harbour")

    assert len(results) == 2
    kinds = {result.kind for result in results}
    assert kinds <= {TurnKind.NARRATOR, TurnKind.OPENING}
    assert TurnKind.ACTION not in kinds
    assert all(result.story_title == "The Harbour Key" for result in results)
    assert any("harbour" in result.snippet.lower() for result in results)
    assert all(result.story_id == "s1" for result in results)


async def test_search_is_case_insensitive_and_matches_any_word_and(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn(
        "s1", 1, TurnKind.NARRATOR, "The Old Library holds a scroll.", None, NOW
    )

    assert await repository.search(1, "old library")
    assert await repository.search(1, "LIBRARY")
    assert not await repository.search(1, "library knife")  # all terms must match


async def test_search_is_per_user(repository: Repository) -> None:
    await repository.upsert_user(1, "a", "A", NOW)
    await repository.upsert_user(2, "b", "B", NOW)
    await repository.create_story(_story("s1", user_id=1))
    await repository.create_story(_story("s2", user_id=2))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour words", None, NOW)
    await repository.append_turn("s2", 1, TurnKind.NARRATOR, "harbour words", None, NOW)

    user1 = await repository.search(1, "harbour")
    user2 = await repository.search(2, "harbour")

    assert [result.story_id for result in user1] == ["s1"]
    assert [result.story_id for result in user2] == ["s2"]


async def test_search_invalid_and_empty_queries_return_nothing(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour words", None, NOW)

    for query in ("", "   ", "(((", '"unclosed', "OR AND", "*", "NEAR("):
        assert await repository.search(1, query) == ()

    with pytest.raises(ValueError, match="limit must be positive"):
        await repository.search(1, "harbour", limit=0)


async def test_fts_sync_on_insert_update_delete(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))

    turn_id = await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour", None, NOW)
    assert len(await repository.search(1, "harbour")) == 1

    await repository._db.execute(  # pyright: ignore[reportPrivateUsage]
        "UPDATE turns SET text = ? WHERE id = ?", ("mountain", turn_id)
    )
    assert await repository.search(1, "harbour") == ()
    assert len(await repository.search(1, "mountain")) == 1

    await repository._db.execute(  # pyright: ignore[reportPrivateUsage]
        "DELETE FROM turns WHERE id = ?", (turn_id,)
    )
    assert await repository.search(1, "mountain") == ()


async def test_fts_cascade_delete_story(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour", None, NOW)
    assert len(await repository.search(1, "harbour")) == 1

    assert await repository.delete_story(1, "s1") is True
    assert await repository.search(1, "harbour") == ()


async def test_fts_cascade_delete_user(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour", None, NOW)

    assert await repository.delete_user(1) is True
    assert await repository.search(1, "harbour") == ()


async def test_fts_repopulated_and_undo_cleans(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour", None, NOW)
    await repository.append_turn("s1", 2, TurnKind.ACTION, "x", None, NOW)
    await repository.append_turn("s1", 3, TurnKind.NARRATOR, "mountain", None, NOW)

    removed = await repository.delete_turns_from("s1", 2)
    assert removed == 2
    assert await repository.search(1, "mountain") == ()
    assert len(await repository.search(1, "harbour")) == 1


async def test_search_limit(repository: Repository) -> None:
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    for seq in range(1, 11):
        await repository.append_turn("s1", seq, TurnKind.NARRATOR, f"harbour {seq}", None, NOW)

    assert len(await repository.search(1, "harbour", limit=3)) == 3


def test_fts_migration_populates_existing_turns() -> None:
    import sqlite3
    from contextlib import closing

    from destinies.db.migrations import _SCHEMA_V4  # pyright: ignore[reportPrivateUsage]

    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE turns (id INTEGER PRIMARY KEY, story_id TEXT, kind TEXT, text TEXT)"
        )
        connection.execute(
            "INSERT INTO turns (story_id, kind, text) "
            "VALUES ('s1', 'narrator', 'old harbour words')"
        )
        for statement in _SCHEMA_V4:
            connection.execute(statement)
        match = list(
            connection.execute("SELECT rowid FROM turns_fts WHERE turns_fts MATCH 'harbour'")
        )
        assert len(match) == 1


async def test_search_works_on_existing_db_upgrade(repository: Repository) -> None:
    # migration v4 applies cleanly after earlier schema; search on fresh content works
    await repository.upsert_user(1, "p", "P", NOW)
    await repository.create_story(_story("s1"))
    await repository.append_turn("s1", 1, TurnKind.NARRATOR, "harbour", None, NOW)
    assert len(await repository.search(1, "harbour")) == 1
