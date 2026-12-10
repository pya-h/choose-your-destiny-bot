"""Markdown and plain-text reconstruction from narrator rows."""

from __future__ import annotations

from opendestinies.export.html import Chapter, _split_chapters  # pyright: ignore[reportPrivateUsage]
from opendestinies.story.genres import genre_label
from opendestinies.story.models import Story, Turn

_SCENE_BREAK_MARKDOWN = "\n\n* * *\n\n"


def render_markdown(story: Story, turns: list[Turn], *, display_name: str | None = None) -> str:
    chapters = _split_chapters(turns)
    titles = _chapter_titles(chapters, number_offset=1)
    genre = genre_label(story.genre, story.language)
    parts = [
        f"# {story.title}",
        "",
        f"*{genre}*" + (f" · {display_name}" if display_name else ""),
        "",
        f"> {story.synopsis}" if story.synopsis else "",
        "",
    ]
    for index, chapter in enumerate(chapters, start=1):
        heading = titles[index - 1]
        body = _SCENE_BREAK_MARKDOWN.join(
            section.strip() for section in chapter.sections if section.strip()
        )
        parts.extend([f"## {heading}", "", body, ""])
    parts.extend(["---", "", "**The End**", ""])
    return "\n".join(parts).strip() + "\n"


def render_txt(story: Story, turns: list[Turn], *, display_name: str | None = None) -> str:
    chapters = _split_chapters(turns)
    titles = _chapter_titles(chapters, number_offset=1)
    header = [story.title, ""]
    if display_name:
        header.extend([f"A story by {display_name}", ""])
    if story.synopsis:
        header.extend([story.synopsis, ""])
    blocks: list[str] = ["\n".join(header).strip()]
    for index, chapter in enumerate(chapters, start=1):
        section_body = "\n\n* * *\n\n".join(
            section.strip() for section in chapter.sections if section.strip()
        )
        blocks.append(f"{titles[index - 1]}\n\n{section_body}".strip())
    blocks.append("The End")
    return "\n\n".join(blocks).strip() + "\n"


def _chapter_titles(chapters: list[Chapter], *, number_offset: int) -> list[str]:
    return [
        chapter.title or f"Chapter {index + number_offset - 1}"
        for index, chapter in enumerate(chapters, start=1)
    ]
