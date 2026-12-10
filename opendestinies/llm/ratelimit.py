"""In-memory per-provider rate limiting (RPM, RPD, TPM)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime

from opendestinies.config import RegisteredModel
from opendestinies.story.models import ProviderModel
from opendestinies.timeutil import utc_now


@dataclass(frozen=True, slots=True)
class BucketSnapshot:
    requests_this_minute: int
    requests_today: int
    tokens_this_minute: int


class TokenBucket:
    def __init__(
        self,
        rpm: int,
        rpd: int,
        tpm: int,
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._rpm = rpm
        self._rpd = rpd
        self._tpm = tpm
        self._clock = clock
        now = clock()
        self._minute = now.replace(second=0, microsecond=0)
        self._day: date = now.date()
        self._minute_requests = 0
        self._day_requests = 0
        self._minute_tokens = 0

    def _roll(self) -> None:
        now = self._clock()
        minute = now.replace(second=0, microsecond=0)
        if minute != self._minute:
            self._minute = minute
            self._minute_requests = 0
            self._minute_tokens = 0
        if now.date() != self._day:
            self._day = now.date()
            self._day_requests = 0

    def can_spend(self, estimated_tokens: int) -> bool:
        self._roll()
        if self._rpm and self._minute_requests >= self._rpm:
            return False
        if self._rpd and self._day_requests >= self._rpd:
            return False
        return not (self._tpm and self._minute_tokens + estimated_tokens > self._tpm)

    def record_request(self, estimated_tokens: int) -> None:
        self._roll()
        self._minute_requests += 1
        self._day_requests += 1
        self._minute_tokens += estimated_tokens

    def record_usage(self, actual_tokens: int, estimated_tokens: int) -> None:
        self._roll()
        self._minute_tokens += max(0, actual_tokens - estimated_tokens)

    def snapshot(self) -> BucketSnapshot:
        self._roll()
        return BucketSnapshot(
            requests_this_minute=self._minute_requests,
            requests_today=self._day_requests,
            tokens_this_minute=self._minute_tokens,
        )


class RateLimiter:
    def __init__(
        self,
        models: Iterable[RegisteredModel],
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._buckets: dict[str, TokenBucket] = {}
        for registered in models:
            spec = registered.spec
            self._buckets.setdefault(
                spec.name,
                TokenBucket(spec.rpm, spec.rpd, spec.tpm, clock=clock),
            )

    def bucket_for(self, ref: ProviderModel) -> TokenBucket:
        bucket = self._buckets.get(ref.provider)
        if bucket is None:
            raise KeyError(f"no rate bucket for {ref}")
        return bucket
