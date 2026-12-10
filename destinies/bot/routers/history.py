"""Story history: paginated list, story view, recap, read, delete, stats."""

from __future__ import annotations

import asyncio
import base64
import json
from datetime import datetime
from typing import cast

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from destinies.bot.callbacks import decode, encode
from destinies.bot.i18n import Translator
from destinies.bot.keyboards import back_to_menu
from destinies.bot.streaming import render_chunks
from destinies.db.repository import Repository
from destinies.story.context import narrator_texts
from destinies.story.genres import genre_label
from destinies.story.models import StoryCursor, StoryStatus, TurnKind, User
from destinies.story.text import has_control_characters

router = Router(name="history")

PAGE_SIZE = 5
_READ_PACE_SECONDS = 0.05
_SEARCH_RESULTS_LIMIT = 12
_MAX_SEARCH_QUERY_LENGTH = 200
_EXCERPT_LENGTH = 60

_NARRATOR_KINDS = {TurnKind.NARRATOR, TurnKind.OPENING}
_STATUS_KEYS = {
    StoryStatus.ACTIVE: "story_status_active",
    StoryStatus.ENDED: "story_status_ended",
    StoryStatus.GAME_OVER: "story_status_game_over",
    StoryStatus.ABANDONED: "story_status_abandoned",
}


def _encode_cursor(cursor: StoryCursor) -> str:
    raw = json.dumps([cursor.updated_at.isoformat(), cursor.story_id], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_cursor(value: str) -> StoryCursor | None:
    if not value:
        return None
    padding = "=" * (-len(value) % 4)
    try:
        raw = base64.urlsafe_b64decode(value + padding).decode("utf-8")
        document: object = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(document, list):
        return None
    entries = cast("list[object]", document)
    if len(entries) != 2:
        return None
    timestamp, story_id = entries
    if not isinstance(timestamp, str) or not isinstance(story_id, str):
        return None
    try:
        parsed = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return StoryCursor(updated_at=parsed, story_id=story_id)


def _format_date(value: datetime) -> str:
    return value.date().isoformat()


async def show_stories(
    target: Message, translator: Translator, user: User, repository: Repository, cursor: str = ""
) -> None:
    before = _decode_cursor(cursor) if cursor else None
    fetched = await repository.list_stories(user.user_id, PAGE_SIZE + 1, before)
    has_more = len(fetched) > PAGE_SIZE
    stories = fetched[:PAGE_SIZE]

    if not stories:
        await target.answer(translator.t("stories_empty"), reply_markup=back_to_menu(translator))
        return

    title = translator.t("my_stories")
    lines = [title]
    buttons: list[InlineKeyboardButton] = []
    for story in stories:
        status = translator.t(_STATUS_KEYS[story.status])
        lines.append(
            f"• {story.title} — {genre_label(story.genre, story.language)} · {status} "
            f"· {story.turn_count} · {story.word_count}"
        )
        buttons.append(
            InlineKeyboardButton(
                text=f"{story.title[:40]}", callback_data=encode("story", "open", story.id)
            )
        )
    rows = [[button] for button in buttons]
    if has_more:
        rows.append(
            [
                InlineKeyboardButton(
                    text=translator.t("btn_next_page"),
                    callback_data=encode(
                        "stories", "page", _encode_cursor(StoryCursor.after(stories[-1]))
                    ),
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text=translator.t("btn_back"), callback_data=encode("menu", "home"))]
    )
    await target.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _story_view(
    target: Message, translator: Translator, user: User, repository: Repository, story_id: str
) -> None:
    story = await repository.get_story(user.user_id, story_id)
    if story is None:
        await target.answer(translator.t("no_active_story"))
        return
    status = translator.t(_STATUS_KEYS[story.status])
    lines = [
        translator.t("story_view", title=story.title),
        translator.t("story_genre", genre=genre_label(story.genre, story.language)),
        status,
        translator.t("story_turns", turns=story.turn_count),
        translator.t("story_words", words=story.word_count),
        translator.t(
            "story_dates",
            created=_format_date(story.created_at),
            updated=_format_date(story.updated_at),
        ),
    ]
    if story.synopsis:
        lines.append(translator.t("story_synopsis", synopsis=story.synopsis))

    actions: list[InlineKeyboardButton] = []
    if story.status is StoryStatus.ACTIVE:
        actions.append(
            InlineKeyboardButton(
                text=translator.t("btn_continue"), callback_data=encode("menu", "continue")
            )
        )
    actions.append(
        InlineKeyboardButton(
            text=translator.t("btn_recap"), callback_data=encode("story", "recap", story.id)
        )
    )
    actions.append(
        InlineKeyboardButton(
            text=translator.t("read_full_story"), callback_data=encode("story", "read", story.id)
        )
    )
    actions.append(
        InlineKeyboardButton(
            text=translator.t("btn_export"), callback_data=encode("story", "export", story.id)
        )
    )
    actions.append(
        InlineKeyboardButton(
            text=translator.t("btn_delete"), callback_data=encode("story", "delete", story.id)
        )
    )
    rows = _kb_rows(actions, 2)
    rows.append(
        [
            InlineKeyboardButton(
                text=translator.t("btn_back"), callback_data=encode("stories", "home")
            )
        ]
    )
    await target.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def _kb_rows(buttons: list[InlineKeyboardButton], per_row: int) -> list[list[InlineKeyboardButton]]:
    return [buttons[index : index + per_row] for index in range(0, len(buttons), per_row)]


async def _recap(
    target: Message, translator: Translator, user: User, repository: Repository, story_id: str
) -> None:
    story = await repository.get_story(user.user_id, story_id)
    if story is None:
        await target.answer(translator.t("no_active_story"))
        return
    turns = await repository.recent_turns(story.id, 3)
    beats = narrator_texts(turns)
    if not story.synopsis and not beats:
        await target.answer(translator.t("recap_empty"))
        return
    lines = [translator.t("recap_title"), story.title]
    if story.synopsis:
        lines.append(translator.t("recap_synopsis", synopsis=story.synopsis))
    lines.extend(beats)
    await target.answer("\n\n".join(lines))


async def _read_full(
    target: Message, translator: Translator, user: User, repository: Repository, story_id: str
) -> None:
    story = await repository.get_story(user.user_id, story_id)
    if story is None:
        await target.answer(translator.t("no_active_story"))
        return
    all_turns = await repository.recent_turns(story.id, 1_000_000)
    narrator_rows = [turn for turn in all_turns if turn.kind in _NARRATOR_KINDS]
    if not narrator_rows:
        await target.answer(translator.t("recap_empty"))
        return
    for row in narrator_rows:
        for chunk in render_chunks(row.text):
            await target.answer(chunk)
            await asyncio.sleep(_READ_PACE_SECONDS)


async def _stats(
    target: Message, translator: Translator, user: User, repository: Repository
) -> None:
    stats = await repository.story_stats(user.user_id)
    if stats.stories_started == 0:
        await target.answer(translator.t("stats_empty"))
        return
    lines = [
        translator.t("stats_title"),
        translator.t("stats_started", n=stats.stories_started),
        translator.t("stats_finished", n=stats.stories_finished),
        translator.t("stats_turns", n=stats.total_turns),
        translator.t("stats_words", n=stats.total_words),
        translator.t("stats_streak", n=stats.current_streak),
    ]
    if stats.favourite_genre:
        lines.append(translator.t("stats_favourite_genre", genre=stats.favourite_genre))
    await target.answer("\n".join(lines))


# ---------- callbacks ----------


@router.callback_query(F.data.startswith("1.stories."))
async def on_stories(
    callback: CallbackQuery, translator: Translator, user: User, repository: Repository
) -> None:
    await callback.answer()
    target = _message_of(callback)
    if target is None:
        return
    parsed = decode(callback.data or "")
    part = parsed.part if parsed is not None else ""
    rest = parsed.parts[1:] if parsed is not None else ()
    if part in {"home", ""}:
        await show_stories(target, translator, user, repository)
    elif part == "page":
        await show_stories(target, translator, user, repository, cursor=rest[0] if rest else "")


@router.callback_query(F.data.startswith("1.story."))
async def on_story(
    callback: CallbackQuery, translator: Translator, user: User, repository: Repository
) -> None:
    await callback.answer()
    target = _message_of(callback)
    if target is None:
        return
    parsed = decode(callback.data or "")
    if parsed is None or len(parsed.parts) < 2:
        return
    action, story_id = parsed.parts[0], parsed.parts[1]
    if action == "open":
        await _story_view(target, translator, user, repository, story_id)
    elif action == "recap":
        await _recap(target, translator, user, repository, story_id)
    elif action == "read":
        await _read_full(target, translator, user, repository, story_id)
    elif action == "export":
        from destinies.bot.routers.export import export_keyboard

        await target.answer(
            translator.t("settings_export_format"),
            reply_markup=export_keyboard(translator, story_id),
        )
    elif action == "delete":
        await target.answer(
            translator.t("delete_confirm"),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=translator.t("btn_delete"),
                            callback_data=encode("story", "delete_confirm", story_id),
                        ),
                        InlineKeyboardButton(
                            text=translator.t("ns_btn_cancel"),
                            callback_data=encode("story", "delete_cancel", story_id),
                        ),
                    ]
                ]
            ),
        )
    elif action == "delete_confirm":
        story_check = await repository.get_story(user.user_id, story_id)
        if story_check is None:
            await target.answer(translator.t("no_active_story"))
            return
        await repository.delete_story(user.user_id, story_id)
        await target.answer(translator.t("delete_done"))
    elif action == "delete_cancel":
        await target.answer(translator.t("delete_cancelled"))


@router.message(Command("stats"))
async def cmd_stats(
    message: Message, translator: Translator, user: User, repository: Repository, state: FSMContext
) -> None:
    await state.clear()
    await _stats(message, translator, user, repository)


@router.message(Command("search"))
async def cmd_search(
    message: Message,
    translator: Translator,
    user: User,
    repository: Repository,
    state: FSMContext,
    command: CommandObject,
) -> None:
    await state.clear()
    query = (command.args or "").strip()[:_MAX_SEARCH_QUERY_LENGTH]
    if not query:
        await message.answer(translator.t("search_prompt"))
        return
    if has_control_characters(query):
        await message.answer(translator.t("action_invalid"))
        return
    results = await repository.search(user.user_id, query, limit=_SEARCH_RESULTS_LIMIT)
    if not results:
        await message.answer(translator.t("search_empty"))
        return

    lines = [translator.t("search_title")]
    buttons: list[InlineKeyboardButton] = []
    seen_story_ids: set[str] = set()
    for result in results:
        snippet = _excerpt(result.snippet, _EXCERPT_LENGTH)
        headline = result.story_title
        lines.append(f"\n• {headline}: {snippet}" if snippet else f"\n• {headline}")
        if result.story_id not in seen_story_ids:
            seen_story_ids.add(result.story_id)
            buttons.append(
                InlineKeyboardButton(
                    text=_excerpt(headline, _EXCERPT_LENGTH),
                    callback_data=encode("story", "read", result.story_id),
                )
            )
    rows = [[button] for button in buttons[:_SEARCH_RESULTS_LIMIT]]
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def _excerpt(text: str, limit: int) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def _message_of(callback: CallbackQuery) -> Message | None:
    return callback.message if isinstance(callback.message, Message) else None
