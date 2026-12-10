"""Typographic cover image (Pillow) for PDF/EPUB/PNG export."""

from __future__ import annotations

import io

from PIL import Image, ImageDraw

from destinies.export.card_kit import PALETTES, card_font, draw_centered, wrap_text
from destinies.story.genres import genre_label
from destinies.story.models import Story

_WIDTH, _HEIGHT = 1200, 1800


def render_cover_png(story: Story, *, display_name: str | None = None) -> bytes:
    background, accent = PALETTES[story.cover_seed % len(PALETTES)]
    image = Image.new("RGB", (_WIDTH, _HEIGHT), background)
    draw = ImageDraw.Draw(image)
    rtl = story.language.is_rtl
    direction = "rtl" if rtl else "ltr"
    language_code = story.language.value

    title_font = card_font(96)
    subtitle_font = card_font(44)
    small_font = card_font(38)
    border = 48
    draw.rectangle((border, border, _WIDTH - border, _HEIGHT - border), outline=accent, width=4)
    draw.rectangle(
        (border + 18, border + 18, _WIDTH - border - 18, _HEIGHT - border - 18),
        outline=accent,
        width=1,
    )

    inner_width = _WIDTH - 2 * (border + 90)
    title_lines = wrap_text(
        draw, story.title or "Untitled", title_font, inner_width, direction, language_code, 5
    )
    # title height estimate
    line_height = int(96 * 1.25)
    title_height = len(title_lines) * line_height
    title_top = max(200, (_HEIGHT - title_height) // 2 - 120)
    draw_centered(
        draw, title_lines, title_font, title_top, accent, direction, language_code, _WIDTH
    )

    divider_y = title_top + title_height + 30
    draw.line((_WIDTH // 4, divider_y, _WIDTH * 3 // 4, divider_y), fill=accent, width=3)

    genre = genre_label(story.genre, story.language)
    genre_lines = wrap_text(draw, genre, subtitle_font, inner_width, direction, language_code, 2)
    draw_centered(
        draw, genre_lines, subtitle_font, divider_y + 40, accent, direction, language_code, _WIDTH
    )

    author_name = display_name or ""
    if author_name:
        author_text = f"{'داستانی از' if rtl else 'A story by'} {author_name}"
        author_lines = wrap_text(
            draw, author_text, small_font, inner_width, direction, language_code, 2
        )
        draw_centered(
            draw,
            author_lines,
            small_font,
            _HEIGHT - border - 160,
            accent,
            direction,
            language_code,
            _WIDTH,
        )

    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
