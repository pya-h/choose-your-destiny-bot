"""Typographic cover image (Pillow) for PDF/EPUB/PNG export."""

from __future__ import annotations

import io
from collections.abc import Sequence

from PIL import Image, ImageDraw, ImageFont

from destinies.story.genres import genre_label
from destinies.story.models import Story

_FONTS_DIR = __import__("pathlib").Path(__file__).resolve().parents[1] / "assets" / "fonts"

_WIDTH, _HEIGHT = 1200, 1800

_PALETTES: tuple[tuple[tuple[int, int, int], tuple[int, int, int]], ...] = (
    ((24, 36, 58), (232, 197, 108)),
    ((43, 24, 42), (239, 173, 155)),
    ((18, 48, 43), (173, 221, 179)),
    ((48, 34, 22), (224, 190, 145)),
    ((33, 30, 60), (181, 181, 245)),
    ((52, 20, 25), (244, 172, 175)),
    ((24, 42, 52), (165, 214, 227)),
    ((38, 38, 38), (238, 238, 238)),
)


def render_cover_png(story: Story, *, display_name: str | None = None) -> bytes:
    background, accent = _PALETTES[story.cover_seed % len(_PALETTES)]
    image = Image.new("RGB", (_WIDTH, _HEIGHT), background)
    draw = ImageDraw.Draw(image)
    rtl = story.language.is_rtl
    direction = "rtl" if rtl else "ltr"
    language_code = story.language.value

    title_font = _font(96)
    subtitle_font = _font(44)
    small_font = _font(38)
    border = 48
    draw.rectangle((border, border, _WIDTH - border, _HEIGHT - border), outline=accent, width=4)
    draw.rectangle(
        (border + 18, border + 18, _WIDTH - border - 18, _HEIGHT - border - 18),
        outline=accent,
        width=1,
    )

    inner_width = _WIDTH - 2 * (border + 90)
    title_lines = _wrap(
        draw, story.title or "Untitled", title_font, inner_width, direction, language_code, 5
    )
    # title height estimate
    line_height = int(96 * 1.25)
    title_height = len(title_lines) * line_height
    title_top = max(200, (_HEIGHT - title_height) // 2 - 120)
    _draw_centered(
        draw, title_lines, title_font, title_top, accent, direction, language_code, _WIDTH
    )

    divider_y = title_top + title_height + 30
    draw.line((_WIDTH // 4, divider_y, _WIDTH * 3 // 4, divider_y), fill=accent, width=3)

    genre = genre_label(story.genre, story.language)
    genre_lines = _wrap(draw, genre, subtitle_font, inner_width, direction, language_code, 2)
    _draw_centered(
        draw, genre_lines, subtitle_font, divider_y + 40, accent, direction, language_code, _WIDTH
    )

    author_name = display_name or ""
    if author_name:
        author_text = f"{'داستانی از' if rtl else 'A story by'} {author_name}"
        author_lines = _wrap(
            draw, author_text, small_font, inner_width, direction, language_code, 2
        )
        _draw_centered(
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


def _font(size: int) -> ImageFont.FreeTypeFont:
    regular = _FONTS_DIR / "Vazirmatn-Regular.ttf"
    try:
        return ImageFont.truetype(str(regular), size)
    except OSError:
        return ImageFont.load_default(size)  # type: ignore[return-value]  # fallback face


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    direction: str,
    language: str,
    max_lines: int,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        width = _textlength(draw, trial, font, direction, language)
        if width <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    return lines or [text[:30]]


def _textlength(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    direction: str,
    language: str,
) -> float:
    return float(draw.textlength(text, font=font, direction=direction, language=language))  # type: ignore[arg-type]  # pillow typing


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    font: ImageFont.FreeTypeFont,
    top: int,
    color: tuple[int, int, int],
    direction: str,
    language: str,
    width: int,
) -> None:
    line_height = int(font.size * 1.25)
    for index, line in enumerate(lines):
        x = width // 2
        y = top + index * line_height
        draw.text(
            (x, y),
            line,
            font=font,
            fill=color,
            direction=direction,  # type: ignore[arg-type]  # pillow typing
            language=language,
            anchor="mm",
            align="center",
        )
