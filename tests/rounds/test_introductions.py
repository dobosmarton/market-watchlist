"""The introductions: the key-facts line, the replaced span and the page's check."""

import json
from datetime import date
from pathlib import Path

import pytest

from wl.config import Watchlist
from wl.rounds import introductions as ci
from wl.rounds.workspace import Workspace
from wl.store import Store

from .conftest import put

INTRO = (
    "Acme makes pumps and valves for water utilities and chemical plants in Europe and North "
    "America. It sells through its own engineers and a network of distributors in 40 "
    "countries. About two thirds of revenue comes from new equipment and one third from "
    "spare parts and service contracts. In March 2030 it sold its small heating business to "
    "focus on water, which is now its largest market by far and its main source of growth."
)
THESIS = "**Thesis to test:** Can service grow faster than equipment?"
REST = "## Signals to track\n\nService share.\n"
PAGE = (
    "# Acme Corp (ACME)\n\n**Research status:** FY reviewed · **As of:** 2030-03-15\n\n"
    f"## Business and market question\n\nPumps.\n\n{THESIS}\n\n{REST}"
)
LISTED = ci.Listed("XAMS", "ACME")
REVENUE = ci.Revenue(3.0908e9, "EUR", date(2029, 12, 31))
FILE = ci.IntroFile(
    slug="acme", intro=INTRO, headquarters="Rotterdam, Netherlands", founded="1921",
    employees=14_512, employees_year=2029,
)  # fmt: skip
FACTS = (
    "**Key facts:** Headquarters: Rotterdam, Netherlands · Founded: 1921 · "
    "Employees: about 14,500 (2029) · Listed: Euronext Amsterdam (ACME) · "
    "Revenue: EUR 3.1bn (year to Dec 2029)"
)


def written() -> str:
    return ci.with_intro(PAGE, INTRO, FACTS)


def test_the_facts_line_takes_the_listing_and_revenue_from_the_store() -> None:
    assert ci.facts_line(FILE, LISTED, REVENUE) == FACTS


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(247.331e9, "DKK 247bn"), (412.4e6, "DKK 412m"), (1_201_281.0, "DKK 1.2m"),
     (450_000.0, "DKK 0.45m"), (37_250_000.0, "DKK 37.3m")],
    ids=["hundreds-of-billions", "millions", "a-million", "under-a-million", "a-half-rounds-up"],
)  # fmt: skip
def test_revenue_is_written_in_billions_or_millions(amount: float, expected: str) -> None:
    assert ci.revenue_text(ci.Revenue(amount, "DKK", date(2029, 12, 31))).startswith(expected + " ")


def test_a_company_without_sales_has_none_yet() -> None:
    assert (
        ci.revenue_text(ci.Revenue(None, "USD", date(2029, 12, 31)))
        == "none yet (year to Dec 2029)"
    )


def test_a_fiscal_year_ending_in_september_is_named_by_its_month() -> None:
    revenue = ci.revenue_text(ci.Revenue(1.1148e9, "USD", date(2029, 9, 27)))

    assert revenue == "USD 1.1bn (year to Sep 2029)"


def test_a_company_missing_from_the_store_is_not_reported() -> None:
    assert ci.revenue_text(None) == "not reported"


def test_a_missing_headcount_is_not_reported() -> None:
    line = ci.facts_line(FILE.model_copy(update={"employees": None}), LISTED, REVENUE)

    assert "Employees: not reported · " in line


def test_a_worked_out_headcount_says_how() -> None:
    assert (
        ci.employees_text(1_389, 2029, "without Euro-Co") == "about 1,390 (2029, without Euro-Co)"
    )


def test_a_small_headcount_is_kept_whole() -> None:
    assert ci.employees_text(87, 2029) == "about 87 (2029)"


def test_only_the_introduction_changes() -> None:
    before, _, after = written().partition("## Business and market question\n")

    assert (before, after.split(THESIS)[1]) == (
        PAGE.split("## Business", maxsplit=1)[0],
        PAGE.split(THESIS)[1],
    )


def test_the_introduction_and_facts_sit_above_the_thesis() -> None:
    assert f"\n{INTRO}\n\n{FACTS}\n\n{THESIS}" in written()


def test_applying_again_replaces_what_was_written() -> None:
    assert ci.with_intro(written(), INTRO, FACTS) == written()


@pytest.mark.parametrize("bad", ["unlisted", "without a thesis"])
def test_one_introduction_that_does_not_fit_leaves_every_page_alone(
    workspace: Workspace, tmp_path: Path, bad: str
) -> None:
    pages = {"acme": PAGE, "euro-co": PAGE.replace(THESIS, "Thesis.")}
    for slug, page in pages.items():
        put(workspace.page(slug), page)
        intro = FILE.model_copy(update={"slug": slug})
        put(tmp_path / "intros" / f"{slug}.json", intro.model_dump_json())
    listed = {"acme": LISTED} if bad == "unlisted" else dict.fromkeys(pages, LISTED)

    with pytest.raises(ValueError, match="euro-co"):
        _ = ci.apply(workspace, tmp_path / "intros", listed, {})

    assert workspace.page("acme").read_text(encoding="utf-8") == PAGE


def test_a_page_without_the_thesis_line_is_refused() -> None:
    with pytest.raises(ValueError, match="found 0"):
        _ = ci.with_intro(PAGE.replace(THESIS, "Thesis."), INTRO, FACTS)


def test_a_written_page_passes() -> None:
    assert ci.problems(written()) == []


@pytest.mark.parametrize(
    ("intro", "facts", "expected"),
    [
        ("Acme makes pumps. It sells them. It services them.", FACTS, "words"),
        (INTRO.replace(". ", ", "), FACTS, "1 sentences"),
        (INTRO, FACTS.replace("Founded: 1921 · ", ""), "facts labels"),
        (INTRO.replace("by far", "by far — "), FACTS, "em dash"),
        (INTRO.replace("by far", "notably"), FACTS, "banned word: notably"),
    ],
    ids=["too-short", "one-sentence", "a-label-missing", "em-dash", "banned-word"],
)
def test_a_page_fails_on(intro: str, facts: str, expected: str) -> None:
    assert expected in "; ".join(ci.problems(ci.with_intro(PAGE, intro, facts)))


def test_a_page_without_facts_fails() -> None:
    assert ci.problems(PAGE) == ["no key-facts line"]


def test_the_report_names_the_failing_pages(workspace: Workspace) -> None:
    workspace.page("acme").write_text(written())
    workspace.page("euro-co").write_text(PAGE)

    assert ci.report(ci.problems_by_page(workspace)) == [
        "acme      ok",
        "euro-co   no key-facts line",
        "failed: euro-co",
    ]


def test_apply_writes_each_page_from_its_file(workspace: Workspace, tmp_path: Path) -> None:
    intros = tmp_path / "intros"
    intros.mkdir()
    workspace.page("acme").write_text(PAGE)
    _ = (intros / "acme.json").write_text(json.dumps(FILE.model_dump() | {"sources": []}))

    _ = ci.apply(workspace, intros, {"acme": LISTED}, {"acme": REVENUE})

    assert workspace.page("acme").read_text() == written()


def test_the_listing_and_the_revenue_come_from_the_list_and_the_store(
    loaded: Store, watchlist: Watchlist
) -> None:
    revenue = ci.revenues_of(loaded, watchlist)["acme"]

    assert ci.listings_of(watchlist)["acme"] == ci.Listed("XNYS", "ACME")
    assert (revenue.ccy, revenue.period_end) == ("USD", date(2024, 12, 31))
