"""User loading, per-user locks and a handler error boundary."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from opendestinies.bot.i18n import translator_for
from opendestinies.db.repository import Repository
from opendestinies.story.models import User
from opendestinies.timeutil import utc_now

logger = logging.getLogger(__name__)

type Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class UserMiddleware(BaseMiddleware):
    """Create/refresh the user, expose `user`, `translator`, `lock`."""

    def __init__(self, repository: Repository) -> None:
        self._repository = repository
        self._locks: dict[int, asyncio.Lock] = {}

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        incoming = event
        from_user = getattr(incoming, "from_user", None)
        if from_user is None:
            return await handler(event, data)
        user_id = int(from_user.id)
        username = getattr(from_user, "username", None)
        first_name = getattr(from_user, "first_name", None)
        user: User = await self._repository.upsert_user(user_id, username, first_name, utc_now())
        lock = self._locks.setdefault(user_id, asyncio.Lock())
        data["user"] = user
        data["repository"] = self._repository
        data["lock"] = lock
        data["translator"] = translator_for(user.preferences.language)
        return await handler(event, data)


class ErrorBoundaryMiddleware(BaseMiddleware):
    """Log handler errors; reply with a localized friendly message."""

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        try:
            return await handler(event, data)
        except Exception:
            logger.exception(
                "handler failed",
                extra={
                    "event": "handler_error",
                    "update_type": type(event).__name__,
                    "user_id": _user_id(event),
                },
            )
            await _respond(event, data)
            return None


def _user_id(event: TelegramObject) -> int | None:
    from_user = getattr(event, "from_user", None)
    return None if from_user is None else int(from_user.id)


async def _respond(event: TelegramObject, data: dict[str, Any]) -> None:
    translator = data.get("translator")
    text = translator.t("error_generic") if translator is not None else "Please try again."
    try:
        if isinstance(event, Message):
            await event.answer(text)
        elif isinstance(event, CallbackQuery):
            await event.answer(text, show_alert=True)
            if event.message is not None and isinstance(event.message, Message):
                await event.message.answer(text)
    except Exception:
        logger.warning("failed to deliver error reply", extra={"event": "error_reply_failed"})
