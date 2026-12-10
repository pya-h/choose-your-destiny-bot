"""Conservative token estimation used for context budgets and rate limiting."""

from __future__ import annotations

# three characters per token is deliberately pessimistic for Latin and Persian
_CHARS_PER_TOKEN = 3


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // _CHARS_PER_TOKEN)
