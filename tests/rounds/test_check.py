"""The round's check: each step's pass and fail on made-up files, and the report."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import pytest

from wl.rounds import check as steps
from wl.rounds.dashboard.build import DATASETS
from wl.rounds.folder import DASHBOARD_MANIFEST, Pass, passes_of
from wl.store import Store

from .conftest import ROUND, put, watchlist_yaml

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace

NOW = datetime(2030, 3, 15, 18, 30, tzinfo=UTC)
TODAY = NOW.date()
BAD_NOTE = "thesis: Orders recover.\nreviews:\n  - date: 2030-03-15\n    change: sideways\n"
CLAIMS = {
    "slug": "acme",
    "claims": [{"id": "acme-1", "text": "Up 4.2%.", "figures": ["4.2%"], "sample": True}],
}


def verdict(given: str) -> str:
    figures = [{"figure": "4.2%", "verdict": given, "found": "", "url": ""}]
    return json.dumps({"slug": "acme", "verdicts": [{"id": "acme-1", "figures": figures}]})


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a git checkout with one commit in this one's place, apart from the owner's files."""
    root = tmp_path / "checkout"
    monkeypatch.setattr(steps, "CHECKOUT", root)
    put(root / "README.md", "A watchlist.\n")
    author = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    for command in (("init", "-q"), ("add", "."), (*author, "commit", "-qm", "Start")):
        subprocess.run(["git", *command], cwd=root, check=True)  # noqa: S603, S607
    return root


# ---------------------------------------------------------------- the whole check
@pytest.mark.usefixtures("noted_file", "checkout")
def test_a_passing_check_is_recorded(workspace: Workspace, round_: Round) -> None:
    with Store.open(workspace.settings) as store:
        store.query("DELETE FROM raw_checks")  # the example's are long past their day by the round
    lines = steps.check(workspace, round_, NOW).lines()
    assert [line.split()[0] for line in lines] == ["pass"] * 5 + ["skip"] + ["pass"] * 2
    assert passes_of(round_) == (Pass(NOW, skipped=("verdicts",)),)


def test_an_error_in_a_step_is_its_fail_and_no_pass_is_recorded(
    workspace: Workspace, round_: Round, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steps, "CHECKOUT", tmp_path)
    report = steps.check(workspace, round_, NOW)  # no store and no git checkout
    assert report.results["dashboard data"].outcome == "fail"
    assert report.results["private names"].summary == "CalledProcessError"
    assert (report.passed, passes_of(round_)) == (False, ())


def test_a_failing_step_shows_at_most_its_first_output_lines() -> None:
    result = steps.Result("fail", "exit 1", tuple(f"line {i}" for i in range(40)))
    lines = steps.Report({"pages": result}).lines()
    assert (len(lines), lines[-1]) == (steps.OUTPUT_LINES + 2, "    ... and 28 more lines")


# ---------------------------------------------------------------- the notes files
def test_a_notes_file_that_does_not_load_is_named(workspace: Workspace, round_: Round) -> None:
    put(workspace.settings.research_dir / "euro-co.yaml", BAD_NOTE)
    result = steps.research_files(workspace, round_, TODAY)
    assert (result.outcome, result.summary) == ("fail", "1 of 2 do not load")
    assert result.output[0].startswith("euro-co.yaml: ")


def test_no_notes_files_at_all_fail(workspace: Workspace, round_: Round) -> None:
    (workspace.settings.research_dir / "acme.yaml").unlink()
    assert steps.research_files(workspace, round_, TODAY).outcome == "fail"


# ---------------------------------------------------------------- pages, selection, industries
def test_a_page_out_of_order_fails(workspace: Workspace, round_: Round) -> None:
    put(workspace.page("acme"), "# ACME Corp (ACME)\n\nRewritten.\n")
    result = steps.pages(workspace, round_, TODAY)
    assert (result.outcome, result.summary) == ("fail", "1 of 1 changed fail")


def test_the_selection_passes_when_the_workspace_follows_the_list(
    workspace: Workspace, round_: Round
) -> None:
    put(workspace.page("euro-co", retired=True), "# Euro Co\n\n## Retired: 2030-03-15\n")
    put(workspace.settings.watchlist_path, watchlist_yaml("acme", retired=("euro-co",)))
    result = steps.selection(workspace, round_, TODAY)
    assert (result.outcome, result.summary) == ("pass", "1 listed, 1 retired")


def test_a_new_company_needs_a_page_and_an_industry(workspace: Workspace, round_: Round) -> None:
    put(workspace.settings.watchlist_path, watchlist_yaml("acme", "widget-ag"))
    assert steps.selection(workspace, round_, TODAY).output == (
        "widget-ag: no page in companies/",
        "widget-ag: in no industry file",
    )


def test_a_retired_company_needs_its_closing_section(workspace: Workspace, round_: Round) -> None:
    put(workspace.settings.watchlist_path, watchlist_yaml(retired=("acme",)))
    assert steps.selection(workspace, round_, TODAY).output == (
        "acme: retired, but its page is still in companies/",
        "acme: no `## Retired: 2030-03-15` in companies/retired/",
    )


def test_a_flagged_industry_file_fails(workspace: Workspace, round_: Round) -> None:
    put(workspace.settings.industries_dir / "gadgets.yaml", "metric: price_cash\n")
    result = steps.industries(workspace, round_, TODAY)
    assert (result.outcome, result.summary) == ("fail", "1 of 2 flagged")


# ---------------------------------------------------------------- the open checks
@pytest.mark.usefixtures("noted_file")
def test_the_open_checks_are_counted_with_those_that_have_no_date(workspace: Workspace) -> None:
    result = steps.open_checks(workspace, workspace.round(date(2027, 2, 12)), TODAY)
    assert (result.outcome, result.summary) == ("pass", "4 open, 1 without a date")


@pytest.mark.usefixtures("noted_file")
def test_an_open_check_whose_day_has_passed_fails(workspace: Workspace) -> None:
    result = steps.open_checks(workspace, workspace.round(ROUND), TODAY)
    assert (result.outcome, result.output) == ("fail", (
        "acme: cash-conversion, with the results of 2027-02-12",
        "acme: q4-orders, with the results of 2027-02-12",
        "acme: margin-target, due by 2027-03-03",
    ))  # fmt: skip


# ---------------------------------------------------------------- verdicts, dashboard, names
@pytest.mark.parametrize(
    ("given", "outcome", "output"),
    [("confirmed", "pass", ()), ("differs", "fail", ("acme: acme-1 differs",))],
)
def test_the_verdicts_keep_the_round_open_on_a_difference(
    workspace: Workspace, round_: Round, given: str, outcome: str, output: tuple[str, ...]
) -> None:
    put(round_.claims / "acme.json", json.dumps(CLAIMS))
    put(round_.verdicts / "acme.json", verdict(given))
    result = steps.verdicts(workspace, round_, TODAY)
    assert (result.outcome, result.output) == (outcome, output)


@pytest.mark.usefixtures("noted_file")
def test_the_dashboard_step_counts_what_changed_since_the_last_round(
    workspace: Workspace, round_: Round
) -> None:
    put(workspace.rounds / "2030-03-08" / DASHBOARD_MANIFEST, "{}")
    count = len(DATASETS)
    assert steps.dashboard_data(workspace, round_, TODAY).summary == (
        f"{count} files; {count} changed since the last round"
    )


def test_a_private_name_in_a_change_fails(
    workspace: Workspace, round_: Round, checkout: Path
) -> None:
    put(checkout / "notes.md", "We looked at Widget AG.\n")
    result = steps.private_names(workspace, round_, ROUND)
    assert (result.outcome, "widget ag" in result.output) == ("fail", True)
