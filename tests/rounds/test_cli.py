"""The `wl round` commands: what they print, and when they exit with 1."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner, Result

from wl.rounds import cli

from .conftest import PREVIOUS, ROUND

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace
    from wl.settings import Settings


@pytest.fixture(autouse=True)
def _own_settings(workspace: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "Settings", lambda: workspace.settings)


def run(*args: str) -> Result:
    return CliRunner().invoke(cli.app, args)


def _finds(*names: str) -> Callable[[Settings, Path], list[str]]:
    """Stand in for the search of a checkout's changes."""

    def names_in_changes(_settings: Settings, _checkout: Path) -> list[str]:
        return list(names)

    return names_in_changes


def test_start_creates_the_rounds_folder(workspace: Workspace) -> None:
    result = run("start", str(ROUND))

    assert result.exit_code == 0
    assert workspace.round(ROUND).backup.is_dir()


def test_a_step_says_why_it_cannot_go_on(round_: Round) -> None:
    result = run("start", str(round_.day))

    assert result.exit_code == 1
    assert str(round_.folder) in result.stderr


@pytest.mark.parametrize("command", ["check", "scope-brief", "pages", "verdicts"])
def test_a_round_that_was_not_started_is_refused(command: str) -> None:
    result = run(command, str(PREVIOUS))

    assert result.exit_code == 1
    assert f"wl round start {PREVIOUS}" in result.stderr


def test_a_date_that_is_no_date_is_a_usage_error() -> None:
    assert run("start", "yesterday").exit_code == 2


def test_status_without_a_date_lists_the_rounds(round_: Round) -> None:
    result = run("status")

    assert result.exit_code == 0
    assert str(round_.day) in result.stdout


def test_pages_that_did_not_change_pass(round_: Round) -> None:
    assert run("pages", str(round_.day)).exit_code == 0


def test_a_changed_page_without_its_update_fails(workspace: Workspace, round_: Round) -> None:
    page = workspace.page("acme")
    page.write_text(page.read_text(encoding="utf-8") + "\nMore.\n", encoding="utf-8")

    result = run("pages", str(round_.day))

    assert result.exit_code == 1
    assert "acme" in result.stdout


def test_names_fails_on_a_private_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.private_names, "names_in_changes", _finds("acme"))

    result = run("names", str(tmp_path))

    assert result.exit_code == 1
    assert "acme" in result.stdout


def test_names_passes_without_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.private_names, "names_in_changes", _finds())

    assert run("names", str(tmp_path)).exit_code == 0


def test_a_store_that_is_not_there_is_a_reason_not_a_crash(round_: Round) -> None:
    result = run("scope", str(round_.day))

    assert result.exit_code == 1
    assert result.stderr


def test_a_folder_that_is_no_checkout_is_a_reason_not_a_crash(tmp_path: Path) -> None:
    result = run("names", str(tmp_path))

    assert result.exit_code == 1
    assert "git" in result.stderr


def test_a_broken_industry_file_is_a_reason_not_a_crash(workspace: Workspace) -> None:
    (workspace.settings.industries_dir / "broken.yaml").write_text("a: [", encoding="utf-8")

    result = run("industries", "--on", str(ROUND))

    assert result.exit_code == 1
    assert result.stderr
