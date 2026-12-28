"""A round's folder: what starting one backs up, and what its status says."""

from __future__ import annotations

import shutil
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import pytest

from wl.rounds import folder
from wl.rounds.workspace import files_in

from .conftest import PREVIOUS, ROUND, put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace

NOW = datetime(2030, 3, 15, 18, 30, tzinfo=UTC)
LATER = datetime(2030, 3, 16, 9, 0, tzinfo=UTC)
WORKING = ("briefs", "claims", "verdicts", "notion", "dash")


def source_of(workspace: Workspace, kind: str) -> Path:
    settings = workspace.settings
    return {
        "companies": workspace.page("acme"),
        "research": settings.research_dir / "acme.yaml",
        "event_notes": workspace.event_note("acme"),
        "industries": settings.industries_dir / "widgets-eu.yaml",
        "candidates": settings.candidates_dir / "widget-ag.yaml",
    }[kind]


# ---------------------------------------------------------------- start
def test_start_leaves_an_existing_round_folder_as_it_was(workspace: Workspace) -> None:
    kept = put(workspace.round(ROUND).folder / "notes.txt", "kept")
    with pytest.raises(FileExistsError):
        folder.start(workspace, ROUND)
    assert files_in(workspace.round(ROUND).folder) == [kept]


@pytest.mark.parametrize(
    "kind", ["companies", "research", "event_notes", "industries", "candidates"]
)
def test_start_backs_up_each_kind_of_file(workspace: Workspace, round_: Round, kind: str) -> None:
    source = source_of(workspace, kind)
    assert (round_.backup / kind / source.name).read_text() == source.read_text()


def test_start_backs_up_the_watchlist(workspace: Workspace, round_: Round) -> None:
    listed = workspace.settings.watchlist_path
    assert (round_.backup / "watchlist.yaml").read_text() == listed.read_text()


def test_start_backs_up_only_the_files_of_the_folder_itself(workspace: Workspace) -> None:
    put(workspace.page("euro-co", retired=True), "# Euro Co\n")
    folder.start(workspace, ROUND)
    backed_up = files_in(workspace.round(ROUND).backup / "companies")
    assert [path.name for path in backed_up] == ["acme.md"]


@pytest.mark.parametrize("name", WORKING)
def test_start_creates_each_working_folder_empty(round_: Round, name: str) -> None:
    assert list((round_.folder / name).iterdir()) == []


def test_start_works_without_candidates(workspace: Workspace) -> None:
    shutil.rmtree(workspace.settings.candidates_dir)
    folder.start(workspace, ROUND)
    assert files_in(workspace.round(ROUND).backup / "candidates") == []


def test_start_creates_nothing_when_a_source_folder_is_missing(workspace: Workspace) -> None:
    shutil.rmtree(workspace.settings.industries_dir)
    with pytest.raises(FileNotFoundError, match="industries"):
        folder.start(workspace, ROUND)
    assert not workspace.round(ROUND).folder.exists()


# ---------------------------------------------------------------- previous manifests
def a_manifest(workspace: Workspace, name: str) -> Path:
    return put(workspace.rounds / name / folder.DASHBOARD_MANIFEST, "{}")


def previous(workspace: Workspace) -> Path | None:
    return folder.previous_manifest(workspace, ROUND, folder.DASHBOARD_MANIFEST)


def test_the_previous_manifest_is_the_latest_earlier_rounds(workspace: Workspace) -> None:
    names = ("2030-03-01", "2030-03-08", "2030-03-15", "2030-03-22", "_verify")
    manifests = {name: a_manifest(workspace, name) for name in names}
    assert previous(workspace) == manifests["2030-03-08"]


def test_a_round_without_a_manifest_is_passed_over(workspace: Workspace) -> None:
    earlier = a_manifest(workspace, "2030-03-01")
    workspace.round(PREVIOUS).folder.mkdir()
    assert previous(workspace) == earlier


# ---------------------------------------------------------------- status
def test_status_counts_the_files_in_each_folder(workspace: Workspace, round_: Round) -> None:
    put(round_.briefs / "acme.md", "# ACME brief\n")
    assert "briefs       1 file" in folder.status(workspace, ROUND)


def test_status_says_when_the_check_last_passed(workspace: Workspace, round_: Round) -> None:
    folder.record_pass(round_, (), NOW)
    folder.record_pass(round_, ("verdicts",), LATER)
    lines = folder.status(workspace, ROUND)
    assert "check        passed 2030-03-16 09:00 UTC (verdicts skipped)" in lines


def test_every_pass_is_kept(round_: Round) -> None:
    folder.record_pass(round_, (), NOW)
    folder.record_pass(round_, (), LATER)
    assert [passed.at for passed in folder.passes_of(round_)] == [NOW, LATER]


def test_status_refuses_a_round_that_was_not_started(workspace: Workspace) -> None:
    with pytest.raises(FileNotFoundError, match="wl round start 2030-03-08"):
        folder.status(workspace, date(2030, 3, 8))


@pytest.mark.usefixtures("round_")
def test_the_overview_lists_only_round_folders(workspace: Workspace) -> None:
    put(workspace.rounds / "_verify" / "notes.txt", "x")
    put(workspace.rounds / "2030-03-08", "a file, not a round")
    assert [line.split()[0] for line in folder.overview(workspace)] == ["2030-03-15"]


def test_the_overview_says_when_there_are_no_rounds(workspace: Workspace) -> None:
    assert folder.overview(workspace) == [f"no round folders in {workspace.rounds}"]
