from __future__ import annotations

import asyncio
import tracemalloc
from datetime import UTC, datetime

from destinies.db.repository import Repository
from destinies.llm.fake import fake_setup
from destinies.llm.health import HealthRegistry
from destinies.llm.ratelimit import RateLimiter
from destinies.llm.router import LlmRouter, RouterConfig
from destinies.story.engine import EngineConfig, StoryEngine
from destinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    StorySetup,
    Tone,
)

NOW = datetime(2026, 12, 11, tzinfo=UTC)
USERS = 20
TURNS = 5
PEAK_MEMORY_BYTES = 128 * 1024 * 1024


async def test_soak_20_concurrent_users_5_turns(repository: Repository) -> None:
    registry, client = fake_setup()
    limiter = RateLimiter(registry.models)
    health = HealthRegistry()
    router = LlmRouter(
        client=client,
        registry=registry,
        limiter=limiter,
        health=health,
        config=RouterConfig(max_attempts=1, backoff_base_seconds=0.0, backoff_max_seconds=0.0),
    )
    engine = StoryEngine(repository, router, EngineConfig(context_tokens=100_000))

    current = asyncio.current_task()
    baseline_tasks = {task for task in asyncio.all_tasks() if task is not current}

    async def run_user(user_id: int) -> int:
        await repository.upsert_user(user_id, f"user{user_id}", "U", NOW)
        setup = StorySetup(
            user_id=user_id,
            title="Soak",
            genre="mystery",
            seed=None,
            protagonist=None,
            language=Language.EN,
            pov=POV.THIRD,
            tone=Tone.BALANCED,
            difficulty=Difficulty.BALANCED,
            section_length=SectionLength.SHORT,
        )
        result = await engine.start_story(setup)
        assert result.persisted
        for turn in range(TURNS):
            result = await engine.take_action(result.story, f"I take action {turn}.")
            assert result.persisted
        return result.story.turn_count

    tracemalloc.start()
    try:
        results = await asyncio.gather(*(run_user(user_id) for user_id in range(1, USERS + 1)))
        _current_mem, peak_mem = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert results == [1 + TURNS] * USERS

    # no DB lock errors or half turns survived; counters match rows
    assert await repository.repair_orphan_actions() == 0
    for user_id in range(1, USERS + 1):
        story = await repository.get_active_story(user_id)
        assert story is not None
        assert story.turn_count == 1 + TURNS
        # one opening + per-turn (action + narrator); narrator kind counts
        narrator = await repository.recent_narrator(story.id, 1_000_000)
        assert len(narrator) == 1 + TURNS
        assert story.word_count > 0

    leaked_tasks = [
        task
        for task in asyncio.all_tasks()
        if task is not current and not task.done() and task not in baseline_tasks
    ]
    assert leaked_tasks == []

    assert peak_mem < PEAK_MEMORY_BYTES, f"peak memory {peak_mem} exceeded bound"

    # no sqlite lock errors would have surfaced as exceptions above; check schema intact
    check = await repository._db.fetch_one("SELECT COUNT(*) AS value FROM stories")  # pyright: ignore[reportPrivateUsage]  # no repository helper returns raw count
    assert check is not None
