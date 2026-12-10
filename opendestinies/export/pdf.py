"""WeasyPrint rendering in a worker thread behind a semaphore; cleanup."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

_FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_render_semaphore = asyncio.Semaphore(2)


class PdfUnavailableError(Exception):
    """Raised when WeasyPrint cannot render because native libraries are missing."""


def render_pdf_bytes(html_content: str) -> bytes:
    """Render HTML to PDF bytes; synchronous (call in a thread)."""
    try:
        from weasyprint import HTML  # type: ignore[reportMissingTypeStubs]  # no stubs
    except (ImportError, OSError) as exc:
        raise PdfUnavailableError(
            "PDF rendering needs WeasyPrint with its native libraries (Pango, Cairo, GObject); "
            "see https://doc.courtbouillon.org/weasyprint/stable/first_steps.html"
        ) from exc
    try:
        document = HTML(string=html_content, base_url=_FONTS_DIR.as_uri() + "/")
        rendered = document.render()  # type: ignore[reportUnknownMemberType]  # no stubs
        # render to a temp file; always cleaned up
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "story.pdf"
            rendered.write_pdf(target)  # type: ignore[reportUnknownMemberType]  # no stubs
            return target.read_bytes()
    except OSError as exc:
        raise PdfUnavailableError(f"PDF rendering failed: {exc}") from exc


async def render_pdf(html_content: str) -> bytes:
    async with _render_semaphore:
        return await asyncio.to_thread(render_pdf_bytes, html_content)


async def render_pdf_file(html_content: str, destination: Path) -> Path:
    """Render to a temp file; caller is responsible for cleanup."""
    payload = await render_pdf(html_content)
    await asyncio.to_thread(_write_bytes, destination, payload)
    return destination


def _write_bytes(destination: Path, payload: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
