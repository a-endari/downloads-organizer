"""Tests for schedule specification validation and helpers."""

from pathlib import Path

import pytest

from downloads_organizer.schedule import (
    ScheduleSpec,
    _organize_argv,
    _shell_join,
    _windows_join,
    detect_backend,
    shlex_quote,
)


def test_daily_spec_requires_valid_time() -> None:
    with pytest.raises(ValueError, match="HH:MM"):
        ScheduleSpec(mode="daily", time="9am").validate()

    with pytest.raises(ValueError, match="HH:MM"):
        ScheduleSpec(mode="daily", time="25:00").validate()

    ScheduleSpec(mode="daily", time="09:00").validate()
    ScheduleSpec(mode="daily", time="23:59").validate()


def test_on_login_spec_is_valid_without_time() -> None:
    ScheduleSpec(mode="on_login").validate()


def test_unknown_mode_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown schedule mode"):
        ScheduleSpec(mode="hourly").validate()


def test_organize_argv_includes_directory_and_clean_empty(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "downloads"

    spec = ScheduleSpec(
        mode="daily",
        time="09:00",
        directory=directory,
        clean_empty=True,
    )

    argv = _organize_argv(spec)

    assert "organize" in argv
    assert str(directory) in argv
    assert "--clean-empty" in argv


def test_organize_argv_includes_ai_when_enabled() -> None:
    spec = ScheduleSpec(mode="on_login", ai=True)

    assert "--ai" in _organize_argv(spec)


def test_organize_argv_includes_ai_all_when_enabled() -> None:
    spec = ScheduleSpec(mode="on_login", ai=True, ai_all=True)

    assert "--ai-all" in _organize_argv(spec)


def test_shell_join_quotes_paths_with_spaces() -> None:
    joined = _shell_join(["dlo", "organize", "/tmp/My Downloads"])
    assert (
        "'/tmp/My Downloads'" in joined or joined.endswith("/tmp/My Downloads") is False
    )
    assert "My Downloads" in joined


def test_shlex_quote_simple_tokens_unquoted() -> None:
    assert shlex_quote("dlo") == "dlo"
    assert shlex_quote("09:00") == "09:00"


def test_windows_join_quotes_installed_paths_with_spaces() -> None:
    joined = _windows_join(
        [r"C:\Program Files\DLO\dlo.exe", "organize", r"C:\My Downloads"]
    )
    assert '"C:\\Program Files\\DLO\\dlo.exe"' in joined
    assert '"C:\\My Downloads"' in joined


def test_detect_backend_returns_known_name() -> None:
    assert detect_backend() in {"launchd", "systemd", "cron", "windows"}
