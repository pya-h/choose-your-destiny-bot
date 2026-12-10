"""Provider fallback, retries, rate limits and concurrency control."""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from opendestinies.config import ModelRegistry, RegisteredModel
from opendestinies.llm.client import LlmClient
from opendestinies.llm.errors import (
    AllProvidersFailedError,
    ProviderHTTPError,
    ProviderRefusalError,
    ProviderStreamError,
    ProviderTimeoutError,
)
from opendestinies.llm.health import HealthRegistry
from opendestinies.llm.ratelimit import RateLimiter
from opendestinies.llm.tokens import estimate_tokens
from opendestinies.llm.types import (
    ChatRequest,
    StreamEvent,
    StreamStarted,
    TextDelta,
    UsageReport,
)
from opendestinies.story.models import ProviderModel

logger = logging.getLogger(__name__)

type Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RouterConfig:
    max_attempts: int = 3
    backoff_base_seconds: float = 0.5
    backoff_max_seconds: float = 8.0
    max_concurrent: int = 4


class LlmRouter:
    def __init__(
        self,
        *,
        client: LlmClient,
        registry: ModelRegistry,
        limiter: RateLimiter,
        health: HealthRegistry,
        config: RouterConfig = RouterConfig(),
        sleep: Sleep = asyncio.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self._client = client
        self._registry = registry
        self._limiter = limiter
        self._health = health
        self._config = config
        self._sleep = sleep
        self._rng = rng
        self._semaphore = asyncio.Semaphore(config.max_concurrent)

    async def stream(
        self, request: ChatRequest, preferred: ProviderModel | None = None
    ) -> AsyncIterator[StreamEvent]:
        async with self._semaphore:
            candidates = self._candidates(preferred)
            failures: list[str] = []
            for index, registered in enumerate(candidates):
                ref = registered.ref
                if not self._health.is_usable(ref):
                    failures.append(f"{ref}: marked unavailable")
                    continue

                bucket = self._limiter.bucket_for(ref)
                estimated = _estimate_request_tokens(request)
                if estimated > registered.spec.context_tokens:
                    failures.append(
                        f"{ref}: request needs ~{estimated} tokens, "
                        f"context holds {registered.spec.context_tokens}"
                    )
                    continue
                if not bucket.can_spend(estimated):
                    failures.append(f"{ref}: rate limit reached")
                    continue

                for attempt in range(1, self._config.max_attempts + 1):
                    if attempt > 1 and not bucket.can_spend(estimated):
                        failures.append(f"{ref}: rate limit reached")
                        break
                    started = False
                    chars = 0
                    try:
                        bucket.record_request(estimated)
                        async for event in self._client.stream_chat(
                            registered.spec, ref.model, request
                        ):
                            if isinstance(event, TextDelta) and event.text:
                                chars += len(event.text)
                                if not started:
                                    started = True
                                    yield StreamStarted(
                                        provider=ref,
                                        fallback_from=(
                                            preferred
                                            if preferred is not None and ref != preferred
                                            else None
                                        ),
                                    )
                            elif (
                                isinstance(event, UsageReport)
                                and event.usage.total_tokens is not None
                            ):
                                bucket.record_usage(event.usage.total_tokens, estimated)
                            yield event

                        if not started:
                            raise ProviderStreamError(ref.provider, "provider returned no text")
                        self._health.mark_healthy(ref)
                        logger.info(
                            "turn streamed",
                            extra={
                                "event": "llm_completed",
                                "provider": ref.provider,
                                "model": ref.model,
                                "chars": chars,
                            },
                        )
                        return

                    except ProviderHTTPError as error:
                        self._health.record_error(ref, error)
                        failures.append(f"{ref}: HTTP {error.status}")
                        if error.fallback_blocked or started:
                            raise
                        if error.status == 429 or not error.retryable:
                            break
                        if attempt == self._config.max_attempts:
                            break
                        await self._sleep(self._backoff(attempt))

                    except ProviderRefusalError:
                        # a content refusal will fail on every provider; never retry or fall back
                        raise

                    except (ProviderTimeoutError, ProviderStreamError) as error:
                        self._health.record_error(ref, error)
                        failures.append(f"{ref}: {error.message}")
                        if started:
                            raise
                        if attempt == self._config.max_attempts:
                            break
                        await self._sleep(self._backoff(attempt))

                if index + 1 < len(candidates):
                    logger.warning(
                        "provider failed; falling back",
                        extra={"event": "llm_fallback", "fallback_from": str(ref)},
                    )

            raise AllProvidersFailedError(failures)

    def _candidates(self, preferred: ProviderModel | None) -> tuple[RegisteredModel, ...]:
        auto = self._registry.models
        if preferred is None:
            return auto
        pinned = self._registry.get(preferred)
        if pinned is None:
            logger.warning(
                "pinned model is not configured",
                extra={"event": "model_missing", "model": str(preferred)},
            )
            return auto
        return (pinned, *(item for item in auto if item.ref != preferred))

    def _backoff(self, attempt: int) -> float:
        base = self._config.backoff_base_seconds
        delay = min(base * (2 ** (attempt - 1)), self._config.backoff_max_seconds)
        return delay + self._rng() * base


def _estimate_request_tokens(request: ChatRequest) -> int:
    return sum(estimate_tokens(message.content) for message in request.messages) + (
        request.max_tokens or 0
    )
