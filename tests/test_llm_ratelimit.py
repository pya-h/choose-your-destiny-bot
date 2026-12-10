from datetime import UTC, datetime, timedelta

from opendestinies.config import ProviderName
from opendestinies.llm.ratelimit import RateLimiter, TokenBucket
from opendestinies.story.models import ProviderModel
from tests.support import provider_spec, registry_of

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def test_rpm_and_rpd_reset_on_their_own_boundaries() -> None:
    clock = Clock(NOW)
    bucket = TokenBucket(rpm=2, rpd=3, tpm=0, clock=clock)

    assert bucket.can_spend(0) is True
    bucket.record_request(0)
    bucket.record_request(0)
    assert bucket.can_spend(0) is False

    clock.now += timedelta(minutes=1)
    assert bucket.can_spend(0) is True
    bucket.record_request(0)
    assert bucket.can_spend(0) is False

    clock.now += timedelta(days=1)
    assert bucket.can_spend(0) is True
    assert bucket.snapshot().requests_today == 0


def test_tpm_counts_estimates_and_usage_corrections() -> None:
    clock = Clock(NOW)
    bucket = TokenBucket(rpm=0, rpd=0, tpm=100, clock=clock)

    assert bucket.can_spend(60) is True
    bucket.record_request(60)
    bucket.record_usage(80, 60)

    assert bucket.snapshot().tokens_this_minute == 80
    assert bucket.can_spend(30) is False
    assert bucket.can_spend(20) is True

    clock.now += timedelta(minutes=1)
    assert bucket.can_spend(100) is True


def test_zero_limits_mean_unlimited() -> None:
    bucket = TokenBucket(rpm=0, rpd=0, tpm=0)

    for _ in range(50):
        assert bucket.can_spend(10_000) is True
        bucket.record_request(10_000)


def test_limiter_has_one_bucket_per_provider() -> None:
    registry = registry_of(
        {
            ProviderName.GEMINI.value: provider_spec("gemini", rpm=5),
            ProviderName.GROQ.value: provider_spec("groq", rpm=5),
        }
    )
    limiter = RateLimiter(registry.models)

    assert limiter.bucket_for(ProviderModel("gemini", "any")) is limiter.bucket_for(
        ProviderModel("gemini", "other")
    )
    assert limiter.bucket_for(ProviderModel("gemini", "any")) is not limiter.bucket_for(
        ProviderModel("groq", "any")
    )
