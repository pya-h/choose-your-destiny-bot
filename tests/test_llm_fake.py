import pytest

from opendestinies.llm.errors import ProviderStreamError
from opendestinies.llm.fake import DRY_RUN_STORY, FakeLlmClient, fake_setup
from opendestinies.llm.types import ChatMessage, ChatRequest, TextDelta

REQUEST = ChatRequest(messages=(ChatMessage(role="user", content="Begin."),))


async def test_fake_streams_the_whole_scripted_text() -> None:
    registry, client = fake_setup()
    spec = registry.models[0].spec

    chunks = [
        event.text
        async for event in client.stream_chat(spec, "scripted", REQUEST)
        if isinstance(event, TextDelta)
    ]

    assert "".join(chunks) == DRY_RUN_STORY
    assert len(chunks) > 1


async def test_fake_probe_succeeds() -> None:
    registry, client = fake_setup()

    await client.probe(registry.models[0].spec, "scripted")


async def test_empty_fake_raises() -> None:
    registry, _ = fake_setup()
    client = FakeLlmClient("")

    with pytest.raises(ProviderStreamError, match="empty"):
        async for _ in client.stream_chat(registry.models[0].spec, "scripted", REQUEST):
            pass
