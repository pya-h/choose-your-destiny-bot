"""aiogram application: bot + dispatcher wiring, startup/shutdown."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher

from opendestinies.bot.middlewares import ErrorBoundaryMiddleware, UserMiddleware
from opendestinies.bot.routers import endings, history, menu, onboarding, play, story_setup
from opendestinies.config import ConfigurationError, Settings, build_model_registry
from opendestinies.db.connection import Database
from opendestinies.db.migrations import apply_migrations
from opendestinies.db.repository import Repository
from opendestinies.llm.factory import build_router, engine_config
from opendestinies.logging_setup import setup_logging
from opendestinies.story.engine import StoryEngine

logger = logging.getLogger(__name__)


async def run_bot(settings: Settings | None = None) -> None:
    settings = settings or Settings()
    if settings.telegram_bot_token is None:
        raise ConfigurationError("TELEGRAM_BOT_TOKEN is required to run the bot")

    setup_logging(settings.log_level, settings.log_format, settings.secret_values())

    database = await Database.open(settings.database_path)
    await apply_migrations(database)
    repository = Repository(database)
    await repository.repair_orphan_actions()

    registry = build_model_registry(settings)
    llm_router, llm_client = build_router(settings, registry=registry)
    engine = StoryEngine(repository, llm_router, engine_config(settings, registry))

    play.configure(
        cooldown_seconds=settings.per_user_cooldown_seconds,
        min_chars=settings.stream_min_chars,
        interval=settings.stream_interval_seconds,
    )

    bot = Bot(token=settings.telegram_bot_token.get_secret_value())
    dispatcher = build_dispatcher(repository, engine)

    try:
        await bot.delete_webhook(drop_pending_updates=settings.drop_pending_updates)
        await onboarding.register_all_commands(bot)
        logger.info("bot starting", extra={"event": "bot_start"})
        await dispatcher.start_polling(  # pyright: ignore[reportUnknownMemberType]  # aiogram **kwargs: Any
            bot,
            handle_signals=False,
            close_bot_session=False,
            tasks_shutdown_timeout=5.0,
        )
    finally:
        await play.cancel_active()
        await bot.session.close()
        await llm_client.aclose()
        await database.close()
        logger.info("bot stopped", extra={"event": "bot_stop"})


def build_dispatcher(repository: Repository, engine: StoryEngine) -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.update.middleware(ErrorBoundaryMiddleware())
    dispatcher.update.middleware(UserMiddleware(repository))
    dispatcher["repository"] = repository
    dispatcher["engine"] = engine
    dispatcher.include_router(onboarding.router)
    dispatcher.include_router(story_setup.router)
    dispatcher.include_router(play.router)
    dispatcher.include_router(endings.router)
    dispatcher.include_router(history.router)
    dispatcher.include_router(menu.router)
    return dispatcher
