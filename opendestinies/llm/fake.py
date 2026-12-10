"""Deterministic offline provider used by --dry-run and tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterator

from opendestinies.config import ModelRegistry, ProviderSpec, RegisteredModel
from opendestinies.llm.errors import ProviderStreamError
from opendestinies.llm.types import (
    ChatRequest,
    StreamEvent,
    TextDelta,
    TokenUsage,
    UsageReport,
)
from opendestinies.story.models import ProviderModel

DRY_RUN_STORY = (
    "Rain had been falling on the harbour for three days when the lanterns went out, "
    "one by one, from the sea wall inward. You stand on the wet stones with a brass key "
    "in your hand and no memory of the door it opens. Somewhere below the pier, something "
    "knocks twice against the wood. What do you do?\n"
)

_CHUNK_WORDS = 3


class FakeLlmClient:
    def __init__(self, text: str = DRY_RUN_STORY) -> None:
        self._text = text

    async def stream_chat(
        self, spec: ProviderSpec, model: str, request: ChatRequest
    ) -> AsyncGenerator[StreamEvent, None]:
        if not self._text:
            raise ProviderStreamError(spec.name, "scripted response is empty")
        for chunk in _chunks(self._text):
            yield TextDelta(chunk)
        yield UsageReport(TokenUsage(prompt_tokens=None, completion_tokens=None, total_tokens=None))

    async def probe(self, spec: ProviderSpec, model: str) -> None:
        return None


def fake_setup(text: str = DRY_RUN_STORY) -> tuple[ModelRegistry, FakeLlmClient]:
    spec = ProviderSpec(
        name="fake",
        base_url="http://fake.invalid/v1",
        api_key=None,
        api_key_env=None,
        context_tokens=100_000,
        rpm=0,
        rpd=0,
        tpm=0,
        max_output_tokens=600,
    )
    registry = ModelRegistry((RegisteredModel(ProviderModel("fake", "scripted"), spec),))
    return registry, FakeLlmClient(text)


def _chunks(text: str) -> Iterator[str]:
    words = text.split(" ")
    buffer: list[str] = []
    for position, word in enumerate(words):
        buffer.append(word)
        last = position == len(words) - 1
        if len(buffer) == _CHUNK_WORDS or last:
            chunk = " ".join(buffer)
            if not last:
                chunk += " "
            yield chunk
            buffer.clear()
