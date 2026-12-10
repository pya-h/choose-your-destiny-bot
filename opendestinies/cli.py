"""Command-line interface for OpenDestinies."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TextIO

from opendestinies import __version__
from opendestinies.llm.fake import fake_setup
from opendestinies.llm.health import HealthRegistry
from opendestinies.llm.ratelimit import RateLimiter
from opendestinies.llm.router import LlmRouter
from opendestinies.llm.types import ChatMessage, ChatRequest, TextDelta

# distinct from 2 (bad usage) so scripts can tell "not built yet" from "bad flags"
NOT_WIRED_EXIT = 3


@dataclass(frozen=True, slots=True)
class CliOptions:
    dry_run: bool
    healthcheck: bool


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="opendestinies",
        description="An AI-narrated, open-ended interactive story bot for Telegram.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="play one scripted story against a fake provider, without Telegram or keys",
    )
    parser.add_argument(
        "--healthcheck",
        action="store_true",
        help="check configuration, database access and provider key presence, then exit",
    )
    return parser


def parse_args(argv: Sequence[str] | None = None) -> CliOptions:
    namespace = build_parser().parse_args(argv)
    return CliOptions(
        dry_run=bool(namespace.dry_run),
        healthcheck=bool(namespace.healthcheck),
    )


def main(argv: Sequence[str] | None = None) -> int:
    options = parse_args(argv)
    if options.dry_run:
        run_dry_run(sys.stdout)
        return 0
    mode = "--healthcheck" if options.healthcheck else "polling"
    sys.stderr.write(f"opendestinies: {mode} mode is not implemented yet\n")
    return NOT_WIRED_EXIT


def run_dry_run(out: TextIO) -> None:
    registry, client = fake_setup()
    router = LlmRouter(
        client=client,
        registry=registry,
        limiter=RateLimiter(registry.models),
        health=HealthRegistry(),
    )
    request = ChatRequest(messages=(ChatMessage(role="user", content="Begin."),))

    async def stream_story() -> None:
        async for event in router.stream(request):
            if isinstance(event, TextDelta):
                out.write(event.text)
        out.write("\n")

    asyncio.run(stream_story())
