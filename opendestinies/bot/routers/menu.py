"""Main menu, help and about."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from opendestinies.bot.callbacks import decode
from opendestinies.bot.i18n import Translator
from opendestinies.bot.keyboards import back_to_menu, main_menu
from opendestinies.db.repository import Repository
from opendestinies.story.context import narrator_texts
from opendestinies.story.models import User

router = Router(name="menu")

MENU_CALLBACKS = F.data.startswith("1.menu.")


async def render_menu(target: Message, translator: Translator) -> None:
    await target.answer(translator.t("menu_title"), reply_markup=main_menu(translator))


@router.message(Command("menu"))
async def cmd_menu(message: Message, translator: Translator) -> None:
    await render_menu(message, translator)


@router.message(Command("continue"))
async def cmd_continue(
    message: Message, translator: Translator, user: User, repository: Repository
) -> None:
    await _continue(message, translator, user, repository)


@router.message(Command("help"))
async def cmd_help(message: Message, translator: Translator) -> None:
    await message.answer(translator.t("help_text"), reply_markup=back_to_menu(translator))


@router.message(Command("about"))
async def cmd_about(message: Message, translator: Translator) -> None:
    await message.answer(translator.t("about_text"), reply_markup=back_to_menu(translator))


@router.message(Command("settings"))
async def cmd_settings(message: Message, translator: Translator) -> None:
    await message.answer(translator.t("coming_soon"))  # Phase 10 wires settings


@router.callback_query(MENU_CALLBACKS)
async def on_menu(
    callback: CallbackQuery,
    translator: Translator,
    user: User,
    repository: Repository,
    state: FSMContext,
) -> None:
    parsed = decode(callback.data or "")
    await callback.answer()
    if parsed is None or not isinstance(callback.message, Message):
        return

    target = callback.message
    if parsed.part in {"home", ""}:
        await render_menu(target, translator)
    elif parsed.part == "new":
        from opendestinies.bot.routers.story_setup import open_new_story

        await open_new_story(target, user, repository, translator, state)
    elif parsed.part == "help":
        await target.answer(translator.t("help_text"), reply_markup=back_to_menu(translator))
    elif parsed.part == "about":
        await target.answer(translator.t("about_text"), reply_markup=back_to_menu(translator))
    elif parsed.part == "stories":
        from opendestinies.bot.routers.history import show_stories

        await show_stories(target, translator, user, repository)
    elif parsed.part == "continue":
        await _continue(target, translator, user, repository)
    elif parsed.part == "settings":
        await target.answer(translator.t("coming_soon"))  # Phase 10 wires settings
    # `menu.new` is handled by the story-setup router


async def _continue(
    target: Message, translator: Translator, user: User, repository: Repository
) -> None:
    story = await repository.get_active_story(user.user_id)
    if story is None:
        await target.answer(translator.t("no_active_story"), reply_markup=main_menu(translator))
        return
    turns = await repository.recent_turns(story.id, 3)
    beats = narrator_texts(turns)
    lines = [translator.t("recap_title"), story.title]
    if story.synopsis:
        lines.append(translator.t("recap_synopsis", synopsis=story.synopsis))
    lines.extend(beats)
    await target.answer("\n\n".join(lines), reply_markup=main_menu(translator))
