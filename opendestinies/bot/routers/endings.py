"""Ending renderer per status and a safe placeholder for later export/read buttons."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from opendestinies.bot.callbacks import encode
from opendestinies.bot.i18n import Translator
from opendestinies.story.genres import genre_label
from opendestinies.story.models import Story, StoryStatus

router = Router(name="endings")

_TITLE_KEYS = {
    StoryStatus.ENDED: "end_title",
    StoryStatus.GAME_OVER: "end_title_game_over",
    StoryStatus.ABANDONED: "end_title_abandoned",
}


def render_ending(translator: Translator, story: Story, reason: str | None = None) -> str:
    title_key = _TITLE_KEYS.get(story.status, "end_title")
    lines = [
        translator.t(title_key, title=story.title),
        translator.t(
            "end_stats",
            genre=genre_label(story.genre, story.language),
            turns=story.turn_count,
            words=story.word_count,
        ),
    ]
    if story.synopsis:
        lines.append(translator.t("end_synopsis", synopsis=story.synopsis))
    if reason:
        lines.append(translator.t("end_reason", reason=reason))
    return "\n\n".join(lines)


def ending_keyboard(translator: Translator) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=translator.t("btn_export_pdf"), callback_data=encode("export", "pdf")
                ),
                InlineKeyboardButton(
                    text=translator.t("btn_export_epub"), callback_data=encode("export", "epub")
                ),
            ],
            [
                InlineKeyboardButton(
                    text=translator.t("btn_read"), callback_data=encode("story", "read")
                ),
                InlineKeyboardButton(
                    text=translator.t("btn_new_story"), callback_data=encode("menu", "new")
                ),
            ],
        ]
    )


@router.callback_query(F.data.startswith("1.export."))
async def on_export(callback: CallbackQuery, translator: Translator) -> None:
    await callback.answer()
    # Phase 11 renders PDF/EPUB; keep callbacks answered safely in the meantime
    if isinstance(callback.message, Message):
        await callback.message.answer(translator.t("coming_soon"))


@router.callback_query(F.data == encode("story", "read"))
async def on_read(callback: CallbackQuery, translator: Translator) -> None:
    await callback.answer(translator.t("coming_soon"))  # Phase 9 reads full stories
