import json
from collections.abc import AsyncGenerator

import httpx
import pytest
import respx
from pydantic import SecretStr

from opendestinies.config import ProviderSpec
from opendestinies.llm.client import OpenAICompatibleClient
from opendestinies.llm.errors import (
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeoutError,
)
from opendestinies.llm.types import (
    ChatMessage,
    ChatRequest,
    StreamEvent,
    TextDelta,
    UsageReport,
)
from tests.support import provider_spec

MODEL = "test-model"
REQUEST = ChatRequest(messages=(ChatMessage(role="user", content="hello"),), max_tokens=50)


def _sse(*payloads: str) -> bytes:
    return "".join(f"data: {payload}\n\n" for payload in payloads).encode()


def _delta(text: str) -> str:
    return json.dumps({"choices": [{"delta": {"content": text}}]})


@pytest.fixture
async def client() -> AsyncGenerator[OpenAICompatibleClient, None]:
    instance = OpenAICompatibleClient()
    try:
        yield instance
    finally:
        await instance.aclose()


async def _collect(client: OpenAICompatibleClient, spec: ProviderSpec) -> list[StreamEvent]:
    return [event async for event in client.stream_chat(spec, MODEL, REQUEST)]


async def test_stream_yields_text_and_usage(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        route = respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(
                200,
                content=_sse(
                    _delta("Hel"),
                    _delta("lo"),
                    json.dumps(
                        {
                            "choices": [],
                            "usage": {
                                "prompt_tokens": 3,
                                "completion_tokens": 2,
                                "total_tokens": 5,
                            },
                        }
                    ),
                    "[DONE]",
                ),
                headers={"content-type": "text/event-stream"},
            )
        )
        events = await _collect(client, spec)

    texts = [event.text for event in events if isinstance(event, TextDelta)]
    usages = [event.usage for event in events if isinstance(event, UsageReport)]
    assert texts == ["Hel", "lo"]
    assert len(usages) == 1
    assert usages[0].total_tokens == 5

    request = route.calls.last.request
    body = json.loads(request.content)
    assert body["model"] == MODEL
    assert body["stream"] is True
    assert body["max_tokens"] == 50
    assert request.headers["authorization"] == "Bearer test-key"


async def test_http_error_keeps_status_and_retry_after(
    client: OpenAICompatibleClient,
) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(
                429,
                json={"error": {"message": "slow down"}},
                headers={"retry-after": "17"},
            )
        )
        with pytest.raises(ProviderHTTPError) as info:
            await _collect(client, spec)

    assert info.value.status == 429
    assert info.value.retry_after == 17.0
    assert info.value.retryable is True
    assert info.value.auth_failed is False


async def test_bad_request_is_not_retryable(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(400, json={"error": "bad prompt"})
        )
        with pytest.raises(ProviderHTTPError) as info:
            await _collect(client, spec)

    assert info.value.retryable is False
    assert info.value.fallback_blocked is True


async def test_malformed_stream_chunk(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(200, content=b"data: {not json}\n\n")
        )
        with pytest.raises(ProviderStreamError, match="malformed"):
            await _collect(client, spec)


async def test_timeout_is_typed(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.post(f"{spec.base_url}/chat/completions").mock(
            side_effect=httpx.ReadTimeout("too slow")
        )
        with pytest.raises(ProviderTimeoutError, match="timed out"):
            await _collect(client, spec)


async def test_empty_stream_is_an_error(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(200, content=_sse("[DONE]"))
        )
        with pytest.raises(ProviderStreamError, match="no text"):
            await _collect(client, spec)


async def test_probe_uses_models_endpoint(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        route = respx.get(f"{spec.base_url}/models").mock(
            return_value=httpx.Response(200, json={"data": [{"id": MODEL}]})
        )
        await client.probe(spec, MODEL)

    assert route.called


async def test_probe_rejects_a_model_missing_from_the_list(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.get(f"{spec.base_url}/models").mock(
            return_value=httpx.Response(200, json={"data": [{"id": "some-other-model"}]})
        )
        with pytest.raises(ProviderStreamError, match="not in the provider's model list"):
            await client.probe(spec, MODEL)


async def test_probe_accepts_provider_prefixed_model_ids(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.get(f"{spec.base_url}/models").mock(
            return_value=httpx.Response(200, json={"data": [{"id": f"models/{MODEL}"}]})
        )
        await client.probe(spec, MODEL)


async def test_probe_falls_back_to_a_completion_without_models_endpoint(
    client: OpenAICompatibleClient,
) -> None:
    spec = provider_spec("cloudflare", supports_models_endpoint=False)

    async with respx.mock:
        route = respx.post(f"{spec.base_url}/chat/completions").mock(
            return_value=httpx.Response(200, content=_sse(_delta("ok"), "[DONE]"))
        )
        await client.probe(spec, MODEL)

    body = json.loads(route.calls.last.request.content)
    assert body["max_tokens"] == 1
    assert body["stream"] is True


async def test_probe_reports_auth_failure(client: OpenAICompatibleClient) -> None:
    spec = provider_spec("groq")

    async with respx.mock:
        respx.get(f"{spec.base_url}/models").mock(
            return_value=httpx.Response(401, json={"error": "bad key"})
        )
        with pytest.raises(ProviderHTTPError) as info:
            await client.probe(spec, MODEL)

    assert info.value.auth_failed is True


def test_extra_body_cannot_override_core_fields() -> None:
    spec = ProviderSpec(
        name="gemini",
        base_url="https://example.test/v1",
        api_key=SecretStr("key"),
        api_key_env="GEMINI_API_KEY",
        context_tokens=1000,
        rpm=0,
        rpd=0,
        tpm=0,
        max_output_tokens=100,
        extra_body={"temperature": 0.1, "top_p": 0.9},
    )

    from opendestinies.llm.client import _request_body  # pyright: ignore[reportPrivateUsage]

    body = _request_body("model", REQUEST, spec)

    assert body["temperature"] == 0.9
    assert body["top_p"] == 0.9


def test_stream_options_requests_usage() -> None:
    from opendestinies.llm.client import _request_body  # pyright: ignore[reportPrivateUsage]

    body = _request_body("model", REQUEST, provider_spec("groq"))

    assert body["stream_options"] == {"include_usage": True}


def test_stream_options_can_be_turned_off() -> None:
    from dataclasses import replace

    from opendestinies.llm.client import _request_body  # pyright: ignore[reportPrivateUsage]

    spec = replace(provider_spec("groq"), include_usage=False)
    body = _request_body("model", REQUEST, spec)

    assert "stream_options" not in body
