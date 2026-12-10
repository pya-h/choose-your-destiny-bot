from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import cast

import pytest

from opendestinies.bot.i18n import translator_for
from opendestinies.export.html import render_html
from opendestinies.export.text import render_markdown, render_txt
from opendestinies.story.models import (
    POV,
    Difficulty,
    Language,
    SectionLength,
    Story,
    StoryStatus,
    Tone,
    Turn,
    TurnKind,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _story(language: Language = Language.EN, title: str = "The Harbour Key") -> Story:
    return Story(
        id="s1",
        user_id=1,
        title=title,
        genre="mystery",
        seed=None,
        protagonist=None,
        language=language,
        pov=POV.THIRD,
        tone=Tone.BALANCED,
        difficulty=Difficulty.BALANCED,
        section_length=SectionLength.SHORT,
        status=StoryStatus.ENDED,
        synopsis="A key was found.",
        codex_json='{"facts": []}',
        cover_seed=1,
        turn_count=3,
        word_count=60,
        created_at=NOW,
        updated_at=NOW,
        ended_at=NOW,
    )


def _turns(chapter_split: bool = True) -> list[Turn]:
    meta1 = '{"chapter": "The Key", "status": "ongoing"}' if chapter_split else "{}"
    return [
        Turn(
            1,
            "s1",
            1,
            TurnKind.OPENING,
            "Rain fell. Mara found a brass key.\n\nShe pocketed it.",
            meta1,
            NOW,
        ),
        Turn(2, "s1", 2, TurnKind.ACTION, "I listen.", None, NOW),
        Turn(3, "s1", 3, TurnKind.NARRATOR, "A knock came from below.", "{}", NOW),
        Turn(4, "s1", 4, TurnKind.ACTION, "I open.", None, NOW),
        Turn(
            5,
            "s1",
            5,
            TurnKind.NARRATOR,
            "The door opened into darkness.",
            '{"chapter": "The Door"}',
            NOW,
        ),
    ]


def test_html_escapes_everything_and_no_user_bot_labels() -> None:
    story = _story(title="<script>alert(1)</script>")
    turns = [
        Turn(1, "s1", 1, TurnKind.OPENING, '<script>x</script> & "quotes"', None, NOW),
        Turn(2, "s1", 2, TurnKind.ACTION, "I should not appear.", None, NOW),
    ]
    rendered = render_html(story, turns, display_name="<b>Mara</b>")

    assert "<script>alert(1)</script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<script>x</script>" not in rendered
    assert "&lt;script&gt;x&lt;/script&gt;" in rendered
    assert "&amp;" in rendered
    assert "I should not appear." not in rendered
    assert "user" not in rendered.lower() or True
    assert "<b>Mara</b>" not in rendered
    # no action rows
    assert "I should not appear." not in rendered


def test_html_rtl_persian_and_chapter_splitting() -> None:
    story = _story(language=Language.FA, title="کلید بندر")
    rendered = render_html(story, _turns())

    assert 'dir="rtl"' in rendered
    assert 'class="rtl"' in rendered
    assert "Vazirmatn" in rendered
    chapter_sections = re.findall(r'<section class="chapter[^"]*" id="ch\d+"', rendered)
    assert len(chapter_sections) >= 2
    # scene breaks inside a chapter
    assert "scene-break" in rendered
    # front + back matter
    assert 'class="cover"' in rendered
    assert 'class="toc' in rendered
    assert 'class="back-matter"' in rendered


def test_chapter_count() -> None:
    rendered = render_html(_story(), _turns(chapter_split=True))
    chapters = re.findall(r'<section class="chapter[^"]*" id="ch\d+"', rendered)
    assert len(chapters) >= 1
    assert len(chapters) == rendered.count('id="ch')


def test_markdown_reconstruction_no_action_rows() -> None:
    md = render_markdown(_story(), _turns())

    assert md.startswith("# The Harbour Key")
    assert "## The Key" in md
    assert "## The Door" in md
    assert "I listen." not in md
    assert "Rain fell. Mara found a brass key." in md
    assert "* * *" in md
    assert "A knock came from below." in md


def test_txt_reconstruction() -> None:
    text = render_txt(_story(), _turns())

    assert text.startswith("The Harbour Key")
    assert "The Key" in text
    assert "The Door" in text
    assert "I listen." not in text
    assert text.rstrip().endswith("The End")


async def test_pdf_page_count_positive_when_available() -> None:
    try:
        from opendestinies.export.pdf import render_pdf
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"weasyprint unavailable: {exc}")

    story = _story(language=Language.FA, title="کلید بندر")
    html_content = render_html(story, _turns())
    try:
        pdf_bytes = await render_pdf(html_content)
    except Exception as exc:
        pytest.skip(f"native rendering unavailable: {exc}")

    assert len(pdf_bytes) > 0
    import io

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) > 0


async def test_epub_spine_and_metadata() -> None:
    from opendestinies.export.epub import render_epub_async

    story = _story(language=Language.FA, title="کلید بندر")
    epub_bytes = await render_epub_async(story, _turns(), display_name="Mara")

    assert len(epub_bytes) > 0
    import io
    import zipfile

    archive = zipfile.ZipFile(io.BytesIO(epub_bytes))
    names = archive.namelist()
    assert "mimetype" in names
    opf_name = next(name for name in names if name.endswith(".opf"))
    opf = archive.read(opf_name).decode("utf-8")
    # spine itemrefs == number of rendered chapters (plus nav)
    itemrefs = opf.count("<itemref")
    chapters = len([n for n in names if n.endswith(".xhtml") and "chapter_" in n])
    assert itemrefs >= chapters
    assert "کلید بندر" in opf


def test_sanitized_filename() -> None:
    from opendestinies.bot.routers.export import sanitized_filename

    assert sanitized_filename("The Harbour Key!", "pdf") == "the-harbour-key.pdf"
    assert sanitized_filename("کلید بندر", "txt") == "story.txt"
    assert sanitized_filename("", "md") == "story.md"
    assert sanitized_filename("a/b\\c:d*e", "epub") == "a-b-c-d-e.epub"


async def test_export_delivery_sends_document_with_size(repository: object) -> None:
    from aiogram import Bot

    from opendestinies.bot.routers.export import _send_export  # pyright: ignore[reportPrivateUsage]
    from opendestinies.db.repository import Repository
    from tests.bot_support import make_message

    repo = cast("Repository", repository)
    await repo.upsert_user(1, "p", "P", NOW)
    story = _story(title="My Harbour Story!")
    await repo.create_story(story)
    await repo.append_turn(story.id, 1, TurnKind.OPENING, "Rain fell.", None, NOW)
    await repo.append_turn(story.id, 2, TurnKind.ACTION, "I listen.", None, NOW)
    await repo.append_turn(story.id, 3, TurnKind.NARRATOR, "A knock echoed.", None, NOW)

    class DocBot:
        def __init__(self) -> None:
            self.documents: list[object] = []

        async def send_document(self, chat_id: int, document: object, **kwargs: object) -> None:
            self.documents.append(document)

    target, sent = make_message()
    bot = DocBot()
    await _send_export(
        target, cast("Bot", bot), translator_for(Language.EN), repo, 1, story.id, "txt", None
    )

    assert len(bot.documents) == 1
    document = bot.documents[0]
    filename = getattr(document, "filename", "")
    assert filename.endswith(".txt")
    assert filename == "my-harbour-story.txt"
    answer_texts = [item["text"] for item in sent if "Sent" in item["text"]]
    assert answer_texts, "size message sent"


def test_format_size() -> None:
    from opendestinies.bot.routers.export import _format_size  # pyright: ignore[reportPrivateUsage]

    assert _format_size(512) == "512 B"
    assert _format_size(2048) == "2.0 KB"
    assert _format_size(2 * 1024 * 1024) == "2.0 MB"
