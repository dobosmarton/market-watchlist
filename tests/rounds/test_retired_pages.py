"""A page that leaves the watchlist, its links and README row, and the way back."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from wl.config import load_watchlist
from wl.rounds.retired_pages import Closing, file_pages, remembered

from .conftest import put, watchlist_yaml

if TYPE_CHECKING:
    from wl.rounds.workspace import Workspace
    from wl.store import Store

CLOSING = Closing(
    rule="does_not_perform", view="weakened since 2029-09-01", score="38 of 100, hold"
)
README = """# Tracker

## Coverage

| Company | Ticker | Theme | Status |
| --- | --- | --- | --- |
| [ACME](companies/acme.md) | ACME | Widgets | Q3 reviewed |
| [Euro Co](companies/euro-co.md) | EUR | Gadgets | Q3 reviewed |

## Watchlist change: 2030-01-01

| Company | Central question |
| --- | --- |
| [ACME](companies/acme.md) | Do orders recover? |
"""


def page(name: str, other: str) -> str:
    return (
        f"# {name}\n\n**Research status:** Q3 reviewed · **As of:** 2030-03-08 · **Theme:** W\n\n"
        f"Competes with [{other}]({other}.md). See [the template](../ANALYSIS_TEMPLATE.md).\n"
    )


@pytest.fixture
def linked(workspace: Workspace) -> Workspace:
    """Two companies whose pages name each other, both in the README."""
    put(workspace.readme, README)
    put(workspace.root / "ANALYSIS_TEMPLATE.md", "")
    put(workspace.page("acme"), page("ACME", "euro-co"))
    put(workspace.page("euro-co"), page("EURO-CO", "acme"))
    return workspace


def retire(workspace: Workspace, *slugs: str) -> list[str]:
    """File the pages with these companies retired and the others listed."""
    listed = [slug for slug in ("acme", "euro-co") if slug not in slugs]
    path = put(workspace.settings.watchlist_path, watchlist_yaml(*listed, retired=slugs))
    return file_pages(workspace, load_watchlist(path), lambda _slug: CLOSING)


def test_a_retired_page_moves_with_a_closing_section(linked: Workspace) -> None:
    retire(linked, "acme")
    text = linked.page("acme", retired=True).read_text()
    assert not linked.page("acme").exists()
    assert (
        "## Retired: 2030-03-15\n\n- **Why:** Two weak years\n- **Rule:** does not perform"
    ) in text
    assert "**Research status:** Retired 2030-03-15 · **As of:** 2030-03-08" in text


def test_the_event_notes_move_too(linked: Workspace) -> None:
    retire(linked, "acme")
    assert linked.event_note("acme", retired=True).exists()
    assert not linked.event_note("acme").exists()


@pytest.mark.parametrize("slugs", [("acme",), ("acme", "euro-co")], ids=["one", "both"])
def test_every_link_still_finds_its_file(linked: Workspace, slugs: tuple[str, ...]) -> None:
    retire(linked, *slugs)
    dead = [
        (file.name, target)
        for file in linked.root.rglob("*.md")
        for target in re.findall(r"\]\(([^)]+)\)", file.read_text())
        if not (file.parent / target).resolve().exists()
    ]
    assert dead == []


def test_the_readme_moves_only_the_coverage_row(linked: Workspace) -> None:
    retire(linked, "acme")
    text = linked.readme.read_text()
    assert "| [ACME](companies/retired/acme.md) | 2030-03-15 | Two weak years |" in text
    assert "| [ACME](companies/retired/acme.md) | Do orders recover? |" in text
    assert "| Gadgets | Q3 reviewed |" in text  # the other company's row
    assert "Widgets" not in text


def test_a_second_run_changes_nothing(linked: Workspace) -> None:
    retire(linked, "acme")
    assert retire(linked, "acme") == []


def test_a_company_that_comes_back_gets_its_page_back(linked: Workspace) -> None:
    other = linked.page("euro-co").read_text()
    retire(linked, "acme")
    retire(linked)
    text = linked.page("acme").read_text()
    assert "[euro-co](euro-co.md)" in text
    assert "](../ANALYSIS_TEMPLATE.md)" in text
    assert "## Retired: 2030-03-15" in text
    assert linked.page("euro-co").read_text() == other
    assert "| [ACME](companies/acme.md) | ACME | Test | Back on the list |" in (
        linked.readme.read_text()
    )
    assert linked.event_note("acme").exists()


def test_a_page_in_both_places_is_refused(linked: Workspace) -> None:
    shelved = put(linked.page("acme", retired=True), "an older page")
    with pytest.raises(FileExistsError):
        retire(linked, "acme")
    assert shelved.read_text() == "an older page"


def test_a_readme_it_cannot_edit_leaves_the_page_in_place(linked: Workspace) -> None:
    before = linked.page("acme").read_text()
    put(linked.readme, "# Tracker\n")
    with pytest.raises(ValueError, match="Coverage"):
        retire(linked, "acme")
    assert linked.page("acme").read_text() == before


# ---------------------------------------------------------------- what the store remembers
def test_a_company_with_nothing_logged_says_so(loaded: Store) -> None:
    assert remembered(loaded, "acme") == Closing("not logged", "open", "none logged")
