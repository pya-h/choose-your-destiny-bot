from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

from opendestinies.config import ProviderSpec
from opendestinies.llm.errors import (
    ProviderHTTPError,
    ProviderTimeoutError,
)
from opendestinies.llm.health import HealthRegistry, HealthStatus
from opendestinies.llm.types import ChatRequest, StreamEvent
from opendestinies.story.models import ProviderModel
from tests.support import provider_spec, registry_of

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
GEMINI = ProviderModel("gemini", "gemini-model")
GROQ = ProviderModel("groq", "groq-model")


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class ProbeClient:
    def __init__(self, outcomes: dict[str, Exception | None]) -> None:
        self.outcomes = outcomes
        self.calls: list[tuple[str, str]] = []

    async def probe(self, spec: ProviderSpec, model: str) -> None:
        self.calls.append((spec.name, model))
        outcome = self.outcomes[spec.name]
        if outcome is not None:
            raise outcome

    async def stream_chat(
        self, spec: ProviderSpec, model: str, request: ChatRequest
    ) -> AsyncGenerator[StreamEvent, None]:
        raise NotImplementedError
        yield  # pragma: no cover


def test_unknown_models_are_usable() -> None:
    health = HealthRegistry(clock=Clock(NOW))

    state = health.state(GEMINI)
    assert state.status is HealthStatus.UNKNOWN
    assert health.is_usable(GEMINI) is True


def test_auth_failure_disables_until_restart() -> None:
    clock = Clock(NOW)
    health = HealthRegistry(clock=clock)
    error = ProviderHTTPError("gemini", 401, "bad key")

    state = health.record_error(GEMINI, error)
    assert state.status is HealthStatus.UNAUTHORIZED
    assert health.is_usable(GEMINI) is False

    clock.now += timedelta(days=7)
    assert health.is_usable(GEMINI) is False


def test_rate_limit_sets_a_cooldown() -> None:
    clock = Clock(NOW)
    health = HealthRegistry(clock=clock)
    error = ProviderHTTPError("gemini", 429, "slow down", retry_after=30)

    state = health.record_error(GEMINI, error)
    assert state.status is HealthStatus.COOLDOWN
    assert state.retry_at == NOW + timedelta(seconds=30)
    assert health.is_usable(GEMINI) is False

    clock.now += timedelta(seconds=29)
    assert health.is_usable(GEMINI) is False
    clock.now += timedelta(seconds=2)
    assert health.is_usable(GEMINI) is True


def test_transient_failure_is_still_retried() -> None:
    health = HealthRegistry(clock=Clock(NOW))

    state = health.record_error(GEMINI, ProviderTimeoutError("gemini", "timed out"))
    assert state.status is HealthStatus.UNREACHABLE
    assert health.is_usable(GEMINI) is True


async def test_refresh_caches_until_the_ttl_expires() -> None:
    clock = Clock(NOW)
    health = HealthRegistry(clock=clock, ttl_seconds=600)
    registry = registry_of(
        {
            "gemini": provider_spec("gemini"),
            "groq": provider_spec("groq"),
        }
    )
    client = ProbeClient({"gemini": None, "groq": ProviderHTTPError("groq", 401, "no key")})

    first = await health.refresh(client, registry.models)
    assert [state.status for state in first] == [
        HealthStatus.HEALTHY,
        HealthStatus.UNAUTHORIZED,
    ]
    assert client.calls == [("gemini", "gemini-model"), ("groq", "groq-model")]

    clock.now += timedelta(minutes=5)
    await health.refresh(client, registry.models)
    assert len(client.calls) == 2

    clock.now += timedelta(minutes=6)
    await health.refresh(client, registry.models)
    assert len(client.calls) == 4


async def test_force_refresh_ignores_the_cache() -> None:
    health = HealthRegistry(clock=Clock(NOW))
    registry = registry_of({"gemini": provider_spec("gemini")})
    client = ProbeClient({"gemini": None})

    await health.refresh(client, registry.models)
    await health.refresh(client, registry.models, force=True)

    assert len(client.calls) == 2
