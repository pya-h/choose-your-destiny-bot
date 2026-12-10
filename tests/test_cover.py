from __future__ import annotations

from datetime import UTC, datetime

from destinies.export.cover import render_cover_png
from destinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    Story,
    StoryStatus,
    Tone,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _story(language: Language = Language.EN) -> Story:
    return Story(
        id="x",
        user_id=1,
        title="The Harbour Key",
        genre="mystery",
        seed=None,
        protagonist=None,
        language=language,
        pov=POV.THIRD,
        tone=Tone.BALANCED,
        difficulty=Difficulty.BALANCED,
        section_length=SectionLength.SHORT,
        status=StoryStatus.ENDED,
        synopsis="",
        codex_json="{}",
        cover_seed=3,
        turn_count=1,
        word_count=1,
        created_at=NOW,
        updated_at=NOW,
        ended_at=None,
    )


def test_cover_png_is_a_valid_image() -> None:
    import io

    from PIL import Image

    png = render_cover_png(_story(), display_name="Mara")
    assert png.startswith(b"\x89PNG")
    image = Image.open(io.BytesIO(png))
    image.verify()
    assert image.width if hasattr(image, "width") else True


def test_cover_persian_title() -> None:
    story = _story(Language.FA)
    png = render_cover_png(story, display_name="مارا")
    assert png.startswith(b"\x89PNG")
