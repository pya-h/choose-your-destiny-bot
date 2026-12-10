from __future__ import annotations

import io

from PIL import Image

from destinies.export.quote_card import QuoteCardStyle, render_quote_card
from destinies.story.models import Language


def _png_size(payload: bytes) -> tuple[int, int]:
    image = Image.open(io.BytesIO(payload))
    return image.size


def test_quote_card_renders_valid_png() -> None:
    payload = render_quote_card("Rain fell on the harbour.", style=QuoteCardStyle(title="X"))
    assert payload.startswith(b"\x89PNG")
    assert _png_size(payload) == (1080, 1080)
    assert len(payload) > 1_000


def test_quote_card_rtl_persian_renders() -> None:
    payload = render_quote_card(
        "باران بر بندر می‌بارید.",
        style=QuoteCardStyle(language=Language.FA, title="دریا", attribution="دستان"),
    )
    assert payload.startswith(b"\x89PNG")


def test_quote_card_long_quote_truncated_not_crashing() -> None:
    long_quote = "word " * 500
    payload = render_quote_card(long_quote, style=QuoteCardStyle(title="Long"))
    assert payload.startswith(b"\x89PNG")


def test_quote_card_empty_quote_renders() -> None:
    payload = render_quote_card("", style=QuoteCardStyle(title="Empty"))
    assert payload.startswith(b"\x89PNG")


def test_quote_card_unicode_and_style_variations() -> None:
    for seed in range(8):
        payload = render_quote_card(
            "A shared passage.",
            style=QuoteCardStyle(language=Language.FR, title="T", attribution="A", seed=seed),
        )
        assert payload.startswith(b"\x89PNG")
