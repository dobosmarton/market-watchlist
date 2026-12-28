"""The check of a round's pages, on a made-up page, its backup and its notes file."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from wl.rounds.page_format import UPDATE_PARTS
from wl.rounds.pages import (
    PageCheck,
    broken_rows,
    check_changed_pages,
    check_first_pages,
    follows_previous,
    missing_labels,
    report,
)

from .conftest import put

if TYPE_CHECKING:
    from wl.rounds.workspace import Round, Workspace

PREVIOUS = "## Research update: 2030-03-08"
NEW = "## Research update: 2030-03-15"
HEADER = "**Research status:** Q4 reviewed · **As of:** "
ROW = "| 2030-03-15 | Order guide cut. | [Q1](https://example.com/acme/q1) | Weakened. |"
LOG = (
    "## Evidence and decision log",
    "",
    "| Date | New evidence | Source | Effect on assessment |",
    "| --- | --- | --- | --- |",
    "| 2030-03-08 | Reviewed Q4 2029. | [Q4](https://example.com/acme/q4) | Initial view open. |",
)
EVENT = "{event: Order guide cut}"
CHECKS = "{checks: [q1-orders]}"
BOTH = "{checks: [q1-orders], event: Order guide cut}"


def update(heading: str) -> list[str]:
    labels = [f"**{part}**" for part in UPDATE_PARTS]
    return [heading, "", *(line for label in labels for line in (label, "", "- Text.", ""))]


def before(facts: str = "") -> list[str]:
    return [
        "# Acme Corp (ACME)", "", f"{HEADER}2030-03-08", "", *([facts, ""] if facts else []),
        *update(PREVIOUS), *LOG,
    ]  # fmt: skip


def after(facts: str = "") -> list[str]:
    return [
        "# Acme Corp (ACME)", "", f"{HEADER}2030-03-15", "", *([facts, ""] if facts else []),
        *update(NEW), *update(PREVIOUS), *LOG, ROW,
    ]  # fmt: skip


def note(grounds: str = CHECKS, change: str = "weakened", due: str = "2030-06-01") -> str:
    return (
        "reviews:\n"
        "  - {date: 2030-03-08, change: first review}\n"
        f"  - {{date: 2030-03-15, change: {change}, grounds: {grounds}}}\n"
        "checks:\n"
        "  - {id: q1-orders, status: failed, judged: 2030-03-15, due: 2030-03-10}\n"
        f"  - {{id: q2-margin, due: {due}}}\n"
    )


def checked(
    workspace: Workspace, round_: Round, page: list[str], research: str | None = None
) -> PageCheck:
    """Check ACME's page as the round left it against the one before the round."""
    put(round_.backup / "companies" / "acme.md", "\n".join(before()) + "\n")
    put(workspace.page("acme"), "\n".join(page) + "\n")
    put(workspace.settings.research_dir / "acme.yaml", research or note())
    return check_changed_pages(workspace, round_)[0]


def test_a_page_updated_in_order_passes(workspace: Workspace, round_: Round) -> None:
    assert checked(workspace, round_, after()).passed


def test_a_page_the_round_left_alone_is_unchanged(workspace: Workspace, round_: Round) -> None:
    assert checked(workspace, round_, before()).lines() == ["acme      unchanged"]


# ---------------------------------------------------------------- the page's text
@pytest.mark.parametrize(
    "line",
    [
        pytest.param("- Orders fell — by 6%.", id="em dash"),
        pytest.param("- Notably, orders fell.", id="filler"),
        pytest.param("- Orders fell.- Margin held.", id="joined bullet"),
    ],
)
def test_an_added_line_of_poor_wording_fails(
    workspace: Workspace, round_: Round, line: str
) -> None:
    page = after()
    page.insert(page.index("- Text."), line)
    assert checked(workspace, round_, page).flags == (line,)


def test_a_table_row_of_placeholders_is_no_poor_wording(
    workspace: Workspace, round_: Round
) -> None:
    assert checked(workspace, round_, [*after(), "", "| — | — |"]).flags == ()


def test_a_removed_line_fails(workspace: Workspace, round_: Round) -> None:
    page = [line for line in after() if "2030-03-08 | Reviewed" not in line]
    check = checked(workspace, round_, page)
    assert (check.passed, len(check.removed)) == (False, 2)  # the header line, which may change


@pytest.mark.parametrize(
    ("page", "stands"),
    [
        pytest.param([NEW, PREVIOUS], True, id="directly above"),
        pytest.param([PREVIOUS, NEW], False, id="below"),
        pytest.param([NEW, "## Risks", PREVIOUS], False, id="not directly"),
        pytest.param([NEW], False, id="the previous one is gone"),
    ],
)
def test_the_new_update_stands_above_the_previous_one(
    round_: Round, page: list[str], *, stands: bool
) -> None:
    assert follows_previous(page, [PREVIOUS], round_) is stands


def test_a_changed_key_facts_line_passes(workspace: Workspace, round_: Round) -> None:
    facts = "**Key facts:** Headquarters: Rotterdam · Founded: 1921 · Employees: about {}"
    checked(workspace, round_, after(facts.format("15,100")))
    put(round_.backup / "companies" / "acme.md", "\n".join(before(facts.format("14,500"))) + "\n")
    assert check_changed_pages(workspace, round_)[0].passed


def test_the_labels_the_newest_update_lacks_are_named() -> None:
    page = [line for line in after() if line != "**Interpretation (inference)**"]
    assert missing_labels([*page, *update(PREVIOUS)]) == ("Interpretation (inference)",)


def test_a_label_with_text_after_it_does_not_count() -> None:
    page = [line.replace("snapshot**", "snapshot** (closes)") for line in update(NEW)]
    assert missing_labels(page) == ("Price and market snapshot",)


def test_table_rows_of_another_width_are_given_by_their_line() -> None:
    page = ["| A | B |", "| --- | --- |", "| 1 |", r"| a \| b | 2 |", "", "| C |"]
    assert broken_rows(page) == (3,)


# ---------------------------------------------------------------- the notes file
def test_a_view_moved_on_an_event_alone_is_noted_and_passes(
    workspace: Workspace, round_: Round
) -> None:
    check = checked(workspace, round_, after(), note(EVENT))
    assert (check.passed, "research=ok grounds=event" in check.lines()[0]) == (True, True)


@pytest.mark.parametrize("grounds", [CHECKS, BOTH], ids=["checks alone", "checks and an event"])
def test_a_view_moved_on_a_check_is_not_noted(
    workspace: Workspace, round_: Round, grounds: str
) -> None:
    assert "grounds=" not in checked(workspace, round_, after(), note(grounds)).lines()[0]


@pytest.mark.parametrize(
    ("research", "problem"),
    [
        pytest.param(note(change="mixed"), "log says weakened, file says mixed", id="change"),
        pytest.param("reviews: []\n", "no review dated 2030-03-15", id="no review"),
        pytest.param(note(due="2030-03-14"), "open checks past due: q2-margin", id="overdue"),
    ],
)
def test_a_page_that_differs_from_its_notes_file_fails(
    workspace: Workspace, round_: Round, research: str, problem: str
) -> None:
    check = checked(workspace, round_, after(), research)
    assert (check.passed, check.research.problem) == (False, problem)


def test_a_page_without_a_notes_file_fails(workspace: Workspace, round_: Round) -> None:
    checked(workspace, round_, after())
    (workspace.settings.research_dir / "acme.yaml").unlink()
    assert check_changed_pages(workspace, round_)[0].research.problem == "no acme.yaml"


# ---------------------------------------------------------------- pages that came and went
def test_a_page_that_moved_to_retired_is_checked_no_further(
    workspace: Workspace, round_: Round
) -> None:
    workspace.page("acme").unlink()
    put(workspace.page("acme", retired=True), "## Retired: 2030-03-15\n")
    assert report(check_changed_pages(workspace, round_)) == ["acme      retired"]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        pytest.param("first review", None, id="first review"),
        pytest.param(
            "unchanged",
            "the first review's change is unchanged, not first review",
            id="another change",
        ),
    ],
)
def test_a_new_companys_page_holds_one_first_review(
    workspace: Workspace, round_: Round, change: str, problem: str | None
) -> None:
    row = ROW.replace("Weakened.", "Initial view open.")
    put(workspace.page("euro-co"), "\n".join(["# Euro Co", "", *update(NEW), *LOG[:4], row]) + "\n")
    put(workspace.settings.research_dir / "euro-co.yaml", note(change=change))
    [check] = check_first_pages(workspace, round_)
    assert (check.in_order, check.research.problem) == (True, problem)


def test_the_report_ends_with_the_failing_pages() -> None:
    passing = PageCheck("acme")
    failing = replace(passing, slug="euro-co", in_order=False)
    assert report([passing, failing])[-1] == "failed: euro-co"
