"""The dashboard's data files, built from a made-up page, notes file and store."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import TYPE_CHECKING, NamedTuple

import pytest

from tests.conftest import fiscal_year
from tests.test_check_dates import YEAR_END, check, confirmed, store_dates, yahoo
from tests.test_scores import with_peers
from wl.models import CalendarEvent
from wl.rounds.dashboard import events, figures, list_health, page_rows, scores, track_record
from wl.rounds.dashboard.build import DATASETS, build
from wl.rounds.dashboard.events import EventNote, note_for
from wl.rounds.dashboard.page import GLOSSARY_MARK, page_files
from wl.rounds.dashboard.sources import Sources

from .conftest import PAGE, put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.models import Check
    from wl.rounds.workspace import Workspace
    from wl.store import Store

TODAY = date(2026, 11, 20)
RESULTS = date(2027, 2, 12)
CROSSED = date(2026, 11, 13)  # the day the verdict changed


def _no_record(_store: Store) -> dict[str, object]:
    return {}


@pytest.fixture
def sources(noted: Store, workspace: Workspace, monkeypatch: pytest.MonkeyPatch) -> Sources:
    """Read the sources without the track record, which is slow and which these tests leave out."""
    monkeypatch.setattr("wl.rounds.dashboard.sources.track_record_of", _no_record)
    return Sources.read(noted, workspace, TODAY)


# ---------------------------------------------------------------- the build
def test_every_dataset_is_written_with_its_rows_and_how_they_were_made(
    noted: Store, workspace: Workspace, tmp_path: Path
) -> None:
    built = build(noted, workspace, tmp_path / "dash", TODAY)
    assert sorted(path.stem for path in (tmp_path / "dash").iterdir()) == sorted(
        [*DATASETS, "manifest"]
    )
    written = json.loads((tmp_path / "dash" / "companies.json").read_bytes())
    assert len(written["rows"]) == built.rows["companies"] == 1
    assert written["meta"][0]["label"] == "wl.rounds.dashboard.page_rows.companies"
    assert written["meta"][0]["value"].startswith("def companies(")


def test_building_again_changes_only_the_files_a_changed_page_feeds(
    noted: Store, workspace: Workspace, tmp_path: Path
) -> None:
    build(noted, workspace, tmp_path / "first", TODAY)
    put(workspace.page("acme"), PAGE.replace("| 940 |", "| 950 |"))
    again = build(noted, workspace, tmp_path / "again", TODAY)
    assert again.changed_since(tmp_path / "first" / "manifest.json") == ["metrics"]


# ---------------------------------------------------------------- the pages
def test_a_review_the_store_lacks_is_named(sources: Sources) -> None:
    with pytest.raises(ValueError, match="acme: no review of 2020-01-01"):
        _ = sources.review("acme", "2020-01-01")


def test_a_company_gets_its_text_without_markdown(sources: Sources) -> None:
    [row] = page_rows.companies(sources)
    assert row["business"] == "Acme makes widgets for water utilities."
    assert row["facts"] == [["Headquarters", "Rotterdam"], ["Founded", "1921"]]
    assert (row["risks"], row["theme"]) == ("The order guide.", "Widgets")


def test_a_companys_update_keeps_its_parts_as_markdown(sources: Sources) -> None:
    [row] = page_rows.companies(sources)
    assert (row["update_date"], row["next"]) == ("2026-11-07", "Q4 results.")
    assert row["price_note"] == "- NYSE close **$50.00** on 2026-10-27."


def test_the_log_keeps_the_rounds_with_a_review_and_their_grounds(sources: Sources) -> None:
    [row] = page_rows.research_log(sources)
    assert (row["date"], row["change"], row["standing"]) == ("2026-11-07", "weakened", "weakened")
    assert row["grounds"] == "an event: Order guide cut"
    assert (row["evidence"], row["source_url"]) == ("Orders fell again.", "https://example.com/q3")


# ---------------------------------------------------------------- the scores
def _logged(store: Store, as_of: date, verdict: str) -> None:
    store.query(
        "INSERT INTO score_log SELECT ?, slug, score, ?, gate, coverage_pct, held, buy_from, "
        "sell_to, ?::TIMESTAMP + INTERVAL 36 HOUR, ruleset FROM scores",
        [as_of, verdict, as_of],
    )


class Verdicts(NamedTuple):
    before: str
    now: str


@pytest.fixture
def changed(sources: Sources) -> Verdicts:
    """Log that ACME's verdict became what it is on CROSSED."""
    with_peers(sources.store, 15.0, 18.333, 22.0)  # without a valuation there is no verdict
    [row] = scores.scores(sources)
    now = str(row["verdict"])
    before = "sell" if now != "sell" else "hold"
    _logged(sources.store, CROSSED - timedelta(days=1), before)
    _logged(sources.store, CROSSED, now)
    return Verdicts(before, now)


def _change_shown(sources: Sources) -> tuple[object, ...]:
    [row] = scores.scores(sources)
    return (row["verdict_since"], row["verdict_before"], row["verdict_because"])


def _review_shown(sources: Sources) -> tuple[object, ...]:
    [row] = scores.scores(sources)
    return (row["review_date"], row["review_outcome"], row["review_note"])


def test_a_verdict_that_never_changed_shows_no_change(sources: Sources) -> None:
    assert _change_shown(sources) == (None, None, None)


def test_a_change_older_than_the_step_log_shows_no_cause(
    sources: Sources, changed: Verdicts
) -> None:
    assert _change_shown(sources) == (CROSSED, changed.before, None)


def test_a_verdict_says_since_when_and_why(sources: Sources, changed: Verdicts) -> None:
    sources.store.query(
        "INSERT INTO score_steps VALUES ('2026-11-14 11:00', 1, 'acme', 'financials', 'figures', "
        "50, 50, ?, ?, NULL, NULL, 65, 65, '2026-11-14 11:00')",
        [changed.before, changed.now],
    )

    because = "figures added or corrected for past periods"
    assert _change_shown(sources) == (CROSSED, changed.before, because)


@pytest.mark.usefixtures("changed")
def test_a_verdict_no_review_answers_shows_none(sources: Sources) -> None:
    assert _review_shown(sources) == (None, None, None)


def test_a_verdict_shows_the_review_that_answers_it(sources: Sources, changed: Verdicts) -> None:
    sources.store.query(
        "INSERT INTO raw_challenges VALUES ('acme', ?, ?, 'fragile', 'Why.', '2026-11-20 12:00')",
        [TODAY, changed.now],
    )

    assert _review_shown(sources) == (TODAY, "fragile", "Why.")


# ---------------------------------------------------------------- the rest of the pages
def test_the_metric_history_leaves_out_its_heading(sources: Sources) -> None:
    [row] = page_rows.metrics(sources)
    assert (row["period"], row["value"], row["source_title"]) == ("Q3 2026", "940", "Q3 report")


@pytest.mark.parametrize(
    ("page", "message"),
    [
        pytest.param("# ACME\n", "acme: no research update", id="no update"),
        pytest.param(
            PAGE.replace("**What to check next**", "Next"), "acme: the update lacks next",
            id="a part missing",
        ),
    ],
)  # fmt: skip
def test_a_page_the_dashboard_cannot_read_is_refused(
    sources: Sources, workspace: Workspace, page: str, message: str
) -> None:
    put(workspace.page("acme"), page)
    with pytest.raises(ValueError, match=message):
        page_rows.companies(sources)


# ---------------------------------------------------------------- events and their notes
def a_note(day: date, kind: str = "results") -> EventNote:
    return EventNote(date=day, kind=kind, why="First guidance.", watch="Orders.")


@pytest.mark.parametrize(
    ("kind", "noted_on", "found"),
    [
        pytest.param("results", RESULTS, True, id="on the day"),
        pytest.param("results", date(2027, 1, 10), True, id="an estimate that moved"),
        pytest.param("results", date(2026, 11, 1), False, id="another quarter's"),
        pytest.param("event", date(2027, 2, 11), False, id="an event is its date"),
    ],
)
def test_an_event_takes_the_note_of_its_kind_and_day(
    kind: str, noted_on: date, *, found: bool
) -> None:
    note = a_note(noted_on, kind)
    event = {"slug": "acme", "date": RESULTS, "kind": kind}
    assert note_for(event, {"acme": [note]}) == (note if found else None)


def an_event(day: date, kind: str, source: str) -> CalendarEvent:
    return CalendarEvent.model_validate(
        {
            "slug": "acme",
            "date": day,
            "kind": kind,
            "title": kind,
            "source": source,
            "confirmed": False,
            "url": None,
        }
    )


def test_the_gaps_name_events_without_a_note_and_notes_without_an_event(
    noted: Store, sources: Sources, workspace: Workspace
) -> None:
    noted.replace_upcoming_calendar(
        "acme", "yahoo", [an_event(date(2027, 2, 12), "results", "yahoo")], TODAY
    )
    put(
        workspace.event_note("acme"),
        "- {date: 2027-05-01, kind: event, why: Votes on the merger., watch: The result.}\n",
    )
    gaps = events.note_gaps(sources)
    assert any("no event note: acme 2027-02-12 results" in gap for gap in gaps)
    assert "  event note without an event: acme 2027-05-01 event" in gaps


def test_the_calendar_gives_an_event_its_note(
    noted: Store, sources: Sources, workspace: Workspace
) -> None:
    noted.replace_upcoming_calendar(
        "acme", "yahoo", [an_event(date(2027, 5, 7), "results", "yahoo")], TODAY
    )
    put(
        workspace.event_note("acme"),
        "- {date: 2027-05-07, kind: results, why: First guidance., watch: Orders.}\n",
    )
    found = {str(row["date"]): row["why"] for row in events.calendar(sources)}
    assert found["2027-05-07"] == "First guidance."


# ---------------------------------------------------------------- the checks
@pytest.mark.parametrize(
    ("asked", "event", "shown"),
    [
        pytest.param(
            check(results_for=YEAR_END), yahoo(RESULTS), (RESULTS, "results", True), id="estimate",
        ),
        pytest.param(
            check(results_for=YEAR_END), confirmed(RESULTS), (RESULTS, "results", False),
            id="confirmed",
        ),
        pytest.param(
            check(results_for=date(2027, 6, 30)), yahoo(RESULTS), (None, "results", None),
            id="a period without a date yet",
        ),
        pytest.param(check(), yahoo(RESULTS), (None, None, None), id="undated"),
    ],
)  # fmt: skip
def test_a_check_says_what_answers_it_and_when(
    sources: Sources, asked: Check, event: CalendarEvent, shown: tuple[object, ...]
) -> None:
    store_dates(sources.store, [asked], [event])
    [row] = events.checks(sources)
    assert (row["date"], row["answered_by"], row["estimated"]) == shown


def test_a_check_past_its_day_is_overdue(sources: Sources) -> None:
    store_dates(sources.store, [check(due=TODAY - timedelta(days=1)), check("second", due=TODAY)])
    acme = next(row for row in list_health.company_health(sources) if row["slug"] == "acme")
    assert acme["overdue_checks"] == 1


# ---------------------------------------------------------------- the latest results
def test_the_results_list_only_revenue_and_margin_lines(noted: Store, sources: Sources) -> None:
    # revenue up 20% at the same margin, and half as many shares again
    revenue, *rest = fiscal_year(2025, ebitda=340e6, shares=150e6)
    grown = revenue.model_copy(update={"value": 2.4e9})
    noted.replace_facts("acme", [*fiscal_year(2024, ebitda=300e6, shares=100e6), grown, *rest])
    kinds = noted.query("SELECT kind FROM signals WHERE category = 'fundamental' ORDER BY kind")
    assert [row["kind"] for row in kinds] == ["dilution", "revenue_growing"]
    assert [row["key"] for row in figures.results_signals(sources)] == [
        "acme|revenue|revenue_growing"
    ]


# ---------------------------------------------------------------- the list and the track record
def test_a_company_counts_in_its_industrys_sector(sources: Sources) -> None:
    listed = {row["sector"]: row["companies"] for row in list_health.sectors(sources)}
    assert (listed["Industrials"], listed["Energy"]) == (1, 0)
    assert listed[list_health.NO_SECTOR] == 1  # euro-co, in no industry


def test_a_companys_health_says_what_is_known_of_it(sources: Sources) -> None:
    acme = next(row for row in list_health.company_health(sources) if row["slug"] == "acme")
    assert (acme["view"], acme["price_days"], acme["buyers"]) == ("weakened", 2, None)


def test_an_average_names_the_company_it_leans_on_most() -> None:
    cases = [("Acme", 90.0), ("Acme", 70.0), ("Euro Co", 1.0), ("Widget", 3.0)]
    assert track_record.group_facts(cases) == {
        "companies": 3, "median_excess_pct": 36.5, "leans_on": "Acme", "without_pct": 2.0,
    }  # fmt: skip


def test_an_average_of_one_company_leans_on_none() -> None:
    facts = track_record.group_facts([("Acme", 4.0), ("Acme", 6.0)])
    assert (facts["leans_on"], facts["without_pct"]) == (None, None)


# ---------------------------------------------------------------- the page
def test_the_owners_glossary_goes_into_the_page(tmp_path: Path) -> None:
    put(tmp_path / "page" / "index.html", f"<dl>{GLOSSARY_MARK}</dl>")
    put(tmp_path / "page" / "common.js", "// widgets")
    glossary = put(tmp_path / "glossary.html", "<dt>Widget</dt>\n")
    assert page_files(tmp_path / "page", glossary) == {
        "index.html": b"<dl><dt>Widget</dt></dl>",
        "common.js": b"// widgets",
    }


def test_a_page_without_its_glossary_is_not_published(tmp_path: Path) -> None:
    put(tmp_path / "page" / "index.html", GLOSSARY_MARK)
    with pytest.raises(FileNotFoundError, match=r"glossary\.html is missing"):
        page_files(tmp_path / "page", tmp_path / "glossary.html")


def test_the_repos_page_takes_the_glossary_once(tmp_path: Path) -> None:
    glossary = put(tmp_path / "glossary.html", "<dt>Widget</dt>")
    root = page_rows.__file__.split("src")[0]
    page = page_files(type(tmp_path)(root) / "ui" / "dashboard", glossary)
    assert page["index.html"].count(b"<dt>Widget</dt>") == 1
