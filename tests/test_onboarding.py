from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

from aiogram import Bot
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from opendestinies.bot.callbacks import encode
from opendestinies.bot.i18n import translator_for
from opendestinies.bot.routers.onboarding import on_language, start
from opendestinies.bot.routers.story_setup import NewStory
from opendestinies.db.repository import Repository
from opendestinies.story.models import Language, User, UserPreferences
from tests.bot_support import FakeBot, make_callback, make_message

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _command(args: str | None = None) -> CommandObject:
    return CommandObject(command="start", prefix="/", args=args)


def _state() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))


def _user(user_id: int = 1, onboarded: bool = True, language: Language = Language.EN) -> User:
    return User(
        user_id=user_id,
        username="player",
        first_name="Player",
        preferences=UserPreferences(language=language),
        created_at=NOW,
        last_seen_at=NOW,
        onboarded=onboarded,
    )


async def test_fresh_account_sees_the_language_picker(repository: Repository) -> None:
    message, sent = make_message()
    user = _user(onboarded=False)

    await start(message, user, repository, translator_for(Language.EN), _command(), _state())

    assert sent, "answer expected"
    markup = sent[-1]["reply_markup"]
    buttons = [button for row in markup.inline_keyboard for button in row]
    offered = {button.callback_data for button in buttons}
    for language in Language:
        assert encode("lang", language.value) in offered
    labels = {button.text for button in buttons}
    assert Language.FA.native_name in labels


async def test_returning_user_gets_the_main_menu(repository: Repository) -> None:
    message, sent = make_message()
    user = _user(onboarded=True, language=Language.FA)

    await start(message, user, repository, translator_for(Language.FA), _command(), _state())

    markup = sent[-1]["reply_markup"]
    buttons = [button for row in markup.inline_keyboard for button in row]
    assert any(button.text == translator_for(Language.FA).t("btn_new_story") for button in buttons)


async def test_picking_persian_persists_and_rerenders_welcome_in_persian(
    repository: Repository,
) -> None:
    await repository.upsert_user(1, "player", "Player", NOW)
    user = _user(onboarded=True)
    message, sent = make_message()
    callback, _answered = make_callback(encode("lang", "fa"), message=message)
    bot = FakeBot()

    await on_language(callback, user, repository, cast("Bot", bot), _state())

    updated = await repository.get_user(1)
    assert updated is not None
    assert updated.preferences.language is Language.FA
    assert updated.onboarded is True

    rendered = sent[-1]
    assert rendered["text"].startswith("خوش برگشتی")
    markup = rendered["reply_markup"]
    buttons = [button for row in markup.inline_keyboard for button in row]
    assert any(button.text == translator_for(Language.FA).t("btn_new_story") for button in buttons)

    languages = [language_code for language_code, _commands in bot.command_sets if language_code]
    assert "fa" in languages
    for _language_code, commands in bot.command_sets:
        for command in commands:
            assert command.description


async def test_deep_link_new_opens_the_new_story_flow(repository: Repository) -> None:
    message, _sent = make_message(text="/start new")
    user = _user(onboarded=True)
    state = _state()

    await start(message, user, repository, translator_for(Language.EN), _command(args="new"), state)

    assert await state.get_state() == NewStory.GENRE


async def test_stale_language_callback_is_answered_safely(repository: Repository) -> None:
    message, _ = make_message()
    user = _user()
    callback, _answered = make_callback(encode("lang", "xx"), message=message)

    await on_language(callback, user, repository, cast("Bot", FakeBot()), _state())
    await on_language(
        make_callback("garbage", message=message)[0],
        user,
        repository,
        cast("Bot", FakeBot()),
        _state(),
    )
