from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from aiogram.types import CallbackQuery, Chat, Message
from aiogram.types import User as TelegramUser


def make_message(text: str = "", chat_id: int = 1) -> tuple[Message, list[dict[str, Any]]]:
    message = Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=chat_id, type="private"),
        from_user=TelegramUser(id=chat_id, is_bot=False, first_name="Player"),
        text=text,
    )
    sent: list[dict[str, Any]] = []

    async def answer(rendered: str, **kwargs: Any) -> Message:
        sent.append({"text": rendered, "reply_markup": kwargs.get("reply_markup")})
        return message

    async def edit_text(rendered: str, **kwargs: Any) -> Message:
        sent.append({"text": rendered, "reply_markup": kwargs.get("reply_markup")})
        return message

    object.__setattr__(message, "answer", answer)
    object.__setattr__(message, "edit_text", edit_text)
    return message, sent


def make_callback(
    data: str, message: Message | None = None, user_id: int = 1
) -> tuple[CallbackQuery, list[str | None]]:
    query = CallbackQuery(
        id="cb1",
        from_user=TelegramUser(id=user_id, is_bot=False, first_name="Player"),
        chat_instance="ci",
        message=message,
        data=data,
    )
    answered: list[str | None] = []

    async def answer(text: str | None = None, **kwargs: Any) -> bool:
        answered.append(text)
        return True

    object.__setattr__(query, "answer", answer)
    return query, answered


class FakeBot:
    def __init__(self) -> None:
        self.command_sets: list[tuple[str | None, list[Any]]] = []

    async def set_my_commands(self, commands: Any, **kwargs: Any) -> bool:
        language_code = kwargs.get("language_code")
        self.command_sets.append((language_code, list(commands)))
        return True
