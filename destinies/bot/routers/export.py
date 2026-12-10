"""Per-story export: PDF, EPUB, Markdown, TXT; sanitized filenames; size shown."""

from __future__ import annotations

import asyncio
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from destinies.bot.callbacks import decode, encode
from destinies.bot.i18n import Translator
from destinies.db.repository import Repository
from destinies.export.epub import render_epub_async
from destinies.export.html import render_html
from destinies.export.pdf import render_pdf
from destinies.export.text import render_markdown, render_txt
from destinies.story.models import ExportFormat, Story, Turn, TurnKind, User
from destinies.story.text import has_control_characters

_QUOTE_CHOICES = 8
_MAX_QUOTE_PASSAGE = 600
_QUOTE_KINDS = {TurnKind.NARRATOR, TurnKind.OPENING}

router = Router(name="export")

_FORMATS = tuple(x.value for x in ExportFormat)

_EXTENSIONS = {"pdf": "pdf", "epub": "epub", "markdown": "md", "txt": "txt"}

_FORMAT_KEYS = {
    "pdf": "export_format_pdf",
    "epub": "export_format_epub",
    "markdown": "export_format_markdown",
    "txt": "export_format_txt",
}


def sanitized_filename(story_title: str, extension: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", story_title.strip()).strip("-._").lower()[:60]
    return f"{base or 'story'}.{extension}"


def export_keyboard(translator: Translator, story_id: str | None = None) -> InlineKeyboardMarkup:
    buttons: list[InlineKeyboardButton] = []
    for fmt in _FORMATS:
        data = encode("story_export", fmt, story_id) if story_id else encode("export", fmt)
        buttons.append(
            InlineKeyboardButton(text=translator.t(_FORMAT_KEYS[fmt]), callback_data=data)
        )
    rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _format_size(size: int) -> str:
    if size < 1_024:
        return f"{size} B"
    if size < 1_024 * 1_024:
        return f"{size / 1_024:.1f} KB"
    return f"{size / (1_024 * 1_024):.1f} MB"


async def _render(
    format_value: str, story: Story, turns: list[Turn], display_name: str | None
) -> bytes:
    if format_value == "pdf":
        return await render_pdf(render_html(story, turns, display_name=display_name))
    if format_value == "epub":
        return await render_epub_async(story, turns, display_name=display_name)
    if format_value == "markdown":
        return render_markdown(story, turns, display_name=display_name).encode("utf-8")
    if format_value == "txt":
        return render_txt(story, turns, display_name=display_name).encode("utf-8")
    raise ValueError(f"unknown export format {format_value!r}")


async def _send_export(
    target: Message,
    bot: Bot,
    translator: Translator,
    repository: Repository,
    user_id: int,
    story_id: str,
    format_value: str,
    display_name: str | None,
) -> None:
    if format_value not in _FORMATS:
        await target.answer(translator.t("ns_stale"))
        return
    story = await repository.get_story(user_id, story_id)
    if story is None:
        await target.answer(translator.t("no_active_story"))
        return
    turns = list(await repository.all_turns(story.id))
    payload = await _render(format_value, story, turns, display_name)
    extension = _EXTENSIONS[format_value]
    document = BufferedInputFile(payload, filename=sanitized_filename(story.title, extension))
    await bot.send_document(chat_id=target.chat.id, document=document)
    await target.answer(translator.t("export_sent_size", size=_format_size(len(payload))))


async def _pick_story(repository: Repository, user_id: int) -> Story | None:
    story = await repository.get_active_story(user_id)
    if story is not None:
        return story
    stories = await repository.list_stories(user_id, 1)
    return stories[0] if stories else None


@router.message(Command("export"))
async def cmd_export(
    message: Message, translator: Translator, user: User, repository: Repository, state: FSMContext
) -> None:
    await state.clear()
    story = await _pick_story(repository, user.user_id)
    if story is None:
        await message.answer(translator.t("no_active_story"))
        return
    await message.answer(
        translator.t("settings_export_format"), reply_markup=export_keyboard(translator, story.id)
    )


@router.callback_query(F.data.startswith("1.export."))
async def on_export(
    callback: CallbackQuery, translator: Translator, user: User, repository: Repository, bot: Bot
) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    parsed = decode(callback.data or "")
    format_value = parsed.part if parsed is not None else ""

    story = await _pick_story(repository, user.user_id)
    if story is None:
        await callback.message.answer(translator.t("no_active_story"))
        return
    await _send_export(
        callback.message,
        bot,
        translator,
        repository,
        user.user_id,
        story.id,
        format_value,
        user.username or user.first_name,
    )


@router.callback_query(F.data.startswith("1.story_export."))
async def on_story_export(
    callback: CallbackQuery, translator: Translator, user: User, repository: Repository, bot: Bot
) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    parsed = decode(callback.data or "")
    if parsed is None or len(parsed.parts) < 2:
        await callback.answer(translator.t("ns_stale"))
        return
    format_value, story_id = parsed.parts[0], parsed.parts[1]
    await _send_export(
        callback.message,
        bot,
        translator,
        repository,
        user.user_id,
        story_id,
        format_value,
        user.username or user.first_name,
    )


@router.message(Command("cover"))
async def cmd_cover(
    message: Message, translator: Translator, user: User, repository: Repository, state: FSMContext
) -> None:
    await state.clear()
    story = await _pick_story(repository, user.user_id)
    if story is None:
        await message.answer(translator.t("no_active_story"))
        return
    from destinies.export.cover import render_cover_png

    png = await asyncio.to_thread(
        render_cover_png, story, display_name=user.username or user.first_name
    )
    document = BufferedInputFile(png, filename=sanitized_filename(story.title, "png"))
    await message.answer_document(
        document, caption=translator.t("export_sent_size", size=_format_size(len(png)))
    )


@router.message(Command("quote"))
async def cmd_quote(
    message: Message,
    translator: Translator,
    user: User,
    repository: Repository,
    state: FSMContext,
    command: CommandObject,
) -> None:
    await state.clear()
    story = await _pick_story(repository, user.user_id)
    if story is None:
        await message.answer(translator.t("no_active_story"))
        return

    display_name = user.username or user.first_name
    args = (command.args or "").strip()

    if args:
        if has_control_characters(args):
            await message.answer(translator.t("action_invalid"))
            return
        await _send_quote_card(message, translator, story, args[:_MAX_QUOTE_PASSAGE], display_name)
        return

    narrator = await repository.recent_narrator(story.id, _QUOTE_CHOICES)
    if not narrator:
        await message.answer(translator.t("recap_empty"))
        return
    buttons = [
        InlineKeyboardButton(
            text=_excerpt(turn.text, 48),
            callback_data=encode("quote", "pick", story.id, str(turn.id)),
        )
        for turn in narrator
    ]
    await message.answer(
        translator.t("quote_pick"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button] for button in buttons]),
    )


@router.callback_query(F.data.startswith("1.quote."))
async def on_quote_pick(
    callback: CallbackQuery, translator: Translator, user: User, repository: Repository
) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    parsed = decode(callback.data or "")
    if parsed is None or parsed.part != "pick" or len(parsed.parts) < 3:
        await callback.message.answer(translator.t("ns_stale"))
        return
    story_id = parsed.parts[1]
    try:
        turn_id = int(parsed.parts[2])
    except ValueError:
        await callback.message.answer(translator.t("ns_stale"))
        return
    story = await repository.get_story(user.user_id, story_id)
    if story is None:
        await callback.message.answer(translator.t("no_active_story"))
        return
    turns = await repository.all_turns(story.id)
    match = next((turn for turn in turns if turn.id == turn_id and turn.kind in _QUOTE_KINDS), None)
    if match is None:
        await callback.message.answer(translator.t("ns_stale"))
        return
    await _send_quote_card(
        callback.message,
        translator,
        story,
        match.text[:_MAX_QUOTE_PASSAGE],
        user.username or user.first_name,
    )


async def _send_quote_card(
    target: Message,
    translator: Translator,
    story: Story,
    passage: str,
    display_name: str | None,
) -> None:
    from destinies.export.quote_card import QuoteCardStyle, render_quote_card

    style = QuoteCardStyle(
        language=story.language,
        title=story.title,
        attribution=(display_name or "").strip(),
        seed=story.cover_seed,
    )
    payload = await asyncio.to_thread(render_quote_card, passage, style=style)
    document = BufferedInputFile(payload, filename=sanitized_filename(story.title, "png"))
    await target.answer_document(
        document, caption=translator.t("export_sent_size", size=_format_size(len(payload)))
    )


def _excerpt(text: str, limit: int) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"
