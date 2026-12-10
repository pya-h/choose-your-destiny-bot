"""Command-line interface for OpenDestinies."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass

from opendestinies import __version__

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
    mode = "--dry-run" if options.dry_run else "--healthcheck" if options.healthcheck else "polling"
    sys.stderr.write(f"opendestinies: {mode} mode is not implemented yet\n")
    return NOT_WIRED_EXIT
