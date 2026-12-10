from __future__ import annotations

from typing import cast

from opendestinies.bot.app import build_dispatcher
from opendestinies.db.repository import Repository
from opendestinies.llm.router import LlmRouter
from opendestinies.story.engine import EngineConfig, StoryEngine


def _engine(repository: Repository) -> StoryEngine:
    return StoryEngine(
        repository,
        cast("LlmRouter", object()),
        EngineConfig(context_tokens=1_000),
    )


async def test_build_dispatcher_registers_routers_and_middleware(repository: Repository) -> None:
    dispatcher = build_dispatcher(repository, _engine(repository))

    update_types = dispatcher.resolve_used_update_types()
    assert "message" in update_types
    assert "callback_query" in update_types

    middleware_names = {
        type(m).__name__
        for m in dispatcher.update.middleware._middlewares  # pyright: ignore[reportPrivateUsage]
    }
    assert {"UserMiddleware", "ErrorBoundaryMiddleware"} <= middleware_names
    assert dispatcher["engine"] is not None
