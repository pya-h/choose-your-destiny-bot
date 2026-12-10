import pytest

from opendestinies import __version__
from opendestinies.cli import NOT_WIRED_EXIT, main, parse_args
from opendestinies.llm.fake import DRY_RUN_STORY
from opendestinies.logging_setup import LogFormat, LogLevel


def test_version_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        parse_args(["--version"])

    assert exit_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_help_lists_modes(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        parse_args(["--help"])

    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert "--dry-run" in out
    assert "--healthcheck" in out


def test_modes_are_selected() -> None:
    assert parse_args([]).dry_run is False
    assert parse_args(["--dry-run"]).dry_run is True
    assert parse_args(["--healthcheck"]).healthcheck is True


def test_dry_run_and_healthcheck_are_mutually_exclusive(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        parse_args(["--dry-run", "--healthcheck"])

    assert exit_info.value.code == 2


def test_main_wires_logging_with_configured_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    class FakeSettings:
        log_level = LogLevel.INFO
        log_format = LogFormat.CONSOLE

        def secret_values(self) -> tuple[str, ...]:
            return ("super-secret-token",)

    def record(*args: object) -> None:
        calls.append(args)

    monkeypatch.setattr("opendestinies.cli.Settings", FakeSettings)
    monkeypatch.setattr("opendestinies.cli.setup_logging", record)

    assert main(["--dry-run"]) == 0
    assert len(calls) == 1
    assert calls[0][0] is LogLevel.INFO
    assert calls[0][1] is LogFormat.CONSOLE
    assert calls[0][2] == ("super-secret-token",)


def test_dry_run_streams_the_scripted_story(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dry-run"]) == 0
    assert DRY_RUN_STORY.strip() in capsys.readouterr().out


def test_unwired_healthcheck_exits_with_distinct_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--healthcheck"]) == NOT_WIRED_EXIT
    assert "not implemented yet" in capsys.readouterr().err
