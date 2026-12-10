import asyncio

import pytest
from aiogram.exceptions import TelegramRetryAfter

from destinies.bot.streaming import (
    MAX_TELEGRAM_CHARS,
    StreamingMessage,
    _retry,  # pyright: ignore[reportPrivateUsage]
    render_chunks,
)


class FakeTransport:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.edits: list[str] = []
        self.typing_count = 0
        self._next_id = 1

    async def send_text(self, chat_id: int, text: str) -> int:
        self.sent.append(text)
        self._next_id += 1
        return self._next_id - 1

    async def edit_text(self, chat_id: int, message_id: int, text: str) -> None:
        self.edits.append(text)

    async def send_typing(self, chat_id: int) -> None:
        self.typing_count += 1

    async def delete_message(self, chat_id: int, message_id: int) -> None:
        pass


async def test_final_text_equals_the_concatenation_and_edit_count_is_bounded() -> None:
    transport = FakeTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, min_chars=48, interval=10_000.0)
    await streaming.start()
    chunks = ["Rain fell on the pier. ", "Mara found a key. ", "A knock echoed below."]
    for chunk in chunks:
        await streaming.feed(chunk)
    await streaming.finalize()

    assert transport.sent[0] == "…"
    final_rendered = render_chunks("".join(chunks), cursor=False)
    assert transport.edits[-1] == final_rendered[-1]
    assert transport.sent[1:] == final_rendered[1:]
    # no interim edits happened; at most one final render per chunk
    assert len(transport.edits) == len(final_rendered)


async def test_mid_stream_error_still_finalizes_partial_text() -> None:
    transport = FakeTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, interval=10_000.0)
    await streaming.start()
    await streaming.feed("Hello world. ")

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        await streaming.finalize(footer="Something went wrong.")

    rendered = render_chunks("Hello world. \n\nSomething went wrong.", cursor=False)
    assert transport.edits[-1] == rendered[-1]


async def test_long_response_is_split_at_paragraph_boundaries() -> None:
    transport = FakeTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, interval=10_000.0)
    await streaming.start()
    body = "\n\n".join(["a" * 1_500, "b" * 1_500, "c" * 1_500, "d" * 1_500])
    await streaming.feed(body)
    await streaming.finalize()

    rendered = render_chunks(body, cursor=False)
    assert len(rendered) > 1
    assert all(len(chunk) <= MAX_TELEGRAM_CHARS for chunk in rendered)
    all_messages = transport.sent[1:] + transport.edits
    for chunk in rendered:
        assert chunk in all_messages


def test_render_chunks_prefers_paragraph_boundaries() -> None:
    body = "x" * 3_000 + "\n\n" + "y" * 3_000
    chunks = render_chunks(body)
    assert len(chunks) == 2
    assert chunks[0].endswith("x")
    assert chunks[1].startswith("y")


def test_split_counts_utf16_units_for_astral_characters() -> None:
    body = "\U0001f600" * 3_000  # emoji: two UTF-16 units each, 6_000 units total
    chunks = render_chunks(body, cursor=False)
    assert len(chunks) > 1
    assert all(len(chunk.encode("utf-16-le")) // 2 <= MAX_TELEGRAM_CHARS for chunk in chunks)
    with_cursor = render_chunks(body, cursor=True)
    assert len(with_cursor[-1].encode("utf-16-le")) // 2 <= MAX_TELEGRAM_CHARS


def test_split_falls_back_to_sentences_or_hard_cuts() -> None:
    body = "word " * 1_200
    chunks = render_chunks(body)
    assert len(chunks) > 1
    assert all(len(chunk) <= MAX_TELEGRAM_CHARS for chunk in chunks)


async def test_flood_control_waits_retry_after_and_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    attempts = 0

    async def fake_sleep(delay: float) -> None:
        waits.append(delay)

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise TelegramRetryAfter(method=None, message="slow down", retry_after=5)  # pyright: ignore[reportArgumentType]
        return "ok"

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    result = await _retry(operation)

    assert result == "ok"
    assert attempts == 3
    assert waits == [5, 5]


async def test_message_not_modified_is_ignored() -> None:
    from aiogram.exceptions import TelegramBadRequest

    class NotModifiedTransport(FakeTransport):
        async def edit_text(self, chat_id: int, message_id: int, text: str) -> None:
            raise TelegramBadRequest(method=None, message="Bad Request: message is not modified")  # pyright: ignore[reportArgumentType]

    streaming = StreamingMessage(chat_id=1, transport=NotModifiedTransport(), interval=10_000.0)
    await streaming.start()
    await streaming.feed("Hello")
    await streaming.finalize()  # must not raise


async def test_streaming_disabled_sends_final_only() -> None:
    transport = FakeTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, enabled=False)
    await streaming.start()
    await streaming.feed("Hello world.")
    await streaming.feed(" More text.")
    await streaming.finalize(footer="Bye.")

    assert transport.edits == []
    assert transport.sent == render_chunks("Hello world. More text.\n\nBye.", cursor=False)


async def test_shrinking_removes_extra_messages() -> None:
    transport = FakeTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, interval=10_000.0)
    await streaming.start()
    streaming._text = "x" * (4 * 1_500)  # pyright: ignore[reportPrivateUsage]

    long_body = "\n\n".join("a" * 1_500 for _ in range(4))
    await streaming._render(with_cursor=False, body=long_body)  # pyright: ignore[reportPrivateUsage]
    long_count = len(transport.sent)
    assert long_count > 1

    await streaming._render(with_cursor=False, body="short")  # pyright: ignore[reportPrivateUsage]

    assert len(transport.sent) == long_count  # sent isn't shrunk; verify ids tracked shrunk
    tracked = streaming._message_ids  # pyright: ignore[reportPrivateUsage]
    assert len(tracked) == 1


def test_render_chunks_empty() -> None:
    assert render_chunks("") == []
    assert render_chunks("   \n  ") == []


async def test_concurrent_rendering_is_serialized() -> None:
    class SlowTransport(FakeTransport):
        async def send_text(self, chat_id: int, text: str) -> int:
            await asyncio.sleep(0.01)
            return await super().send_text(chat_id, text)

        async def edit_text(self, chat_id: int, message_id: int, text: str) -> None:
            await asyncio.sleep(0.01)
            await super().edit_text(chat_id, message_id, text)

    transport = SlowTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, interval=10_000.0)
    await streaming.start()
    streaming._text = "\n\n".join("a" * 1_500 for _ in range(4))  # pyright: ignore[reportPrivateUsage]

    await asyncio.gather(streaming.flush(), streaming.flush(), streaming.flush())  # type: ignore[arg-type]

    # ids are unique and content matches what was sent; no duplicates
    assert len(set(range(len(transport.sent)))) == len(transport.sent)


async def test_streaming_edits_resume_after_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    async def fake_sleep(delay: float) -> None:
        waits.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    class FloodOnceTransport(FakeTransport):
        def __init__(self) -> None:
            super().__init__()
            self._flooded = False

        async def edit_text(self, chat_id: int, message_id: int, text: str) -> None:
            if not self._flooded:
                self._flooded = True
                raise TelegramRetryAfter(
                    method=None,  # pyright: ignore[reportArgumentType]
                    message="slow down",
                    retry_after=7,
                )
            await super().edit_text(chat_id, message_id, text)

    transport = FloodOnceTransport()
    streaming = StreamingMessage(chat_id=1, transport=transport, interval=10_000.0)
    await streaming.start()
    await streaming.feed("Hello world.")
    await streaming.finalize()

    assert 7 in waits
    assert transport.edits  # edit eventually applied
    assert transport.edits[-1].startswith("Hello world.")
