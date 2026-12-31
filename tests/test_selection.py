"""The bench, its screen, how firmly each company holds its place, and the list's changes."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
import yaml
from typer.testing import CliRunner

from wl import cli, live, selection
from wl.config import RetiredCompany, Watchlist
from wl.mcp_server import candidates_of
from wl.models import (
    Bench,
    CalendarEvent,
    Candidate,
    CandidateLook,
    Check,
    ListChange,
    ListingFigures,
    PriceBar,
    ResearchNote,
    Review,
    SelectionLimits,
    SelectionName,
)
from wl.pipeline import CandidatesJob
from wl.selection import Move, Plan, apply_plan, read_plan
from wl.sources.base import ProviderError
from wl.sources.candidates import load_bench, load_entry

from .conftest import make_company, with_industry

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wl.config import Company
    from wl.models import ListChangeKind, ThesisChange
    from wl.settings import Settings
    from wl.store import Row, Store

    from .conftest import Fields

ROOT = Path(__file__).parents[1]
TODAY = date(2026, 10, 27)  # the newest close of the `loaded` store


def days_ago(days: int) -> date:
    return TODAY - timedelta(days=days)


# ---------------------------------------------------------------- the files
def example() -> Fields:
    return yaml.safe_load((ROOT / "candidates.example" / "widget-ag.yaml").read_text())


TWICE = [look for _ in range(2) for look in cast("list[Fields]", example()["looks"])]


def bench_of(tmp_path: Path, watchlist: Watchlist, content: Fields, **controls: object) -> Bench:
    directory = tmp_path / "bench"
    directory.mkdir()
    (directory / "widget-ag.yaml").write_text(yaml.safe_dump(content), encoding="utf-8")
    path = tmp_path / "controls.yaml"
    path.write_text(yaml.safe_dump(controls), encoding="utf-8")
    return load_bench(directory, path, watchlist)


def test_the_examples_load(watchlist: Watchlist) -> None:
    bench = load_bench(ROOT / "candidates.example", ROOT / "selection.example.yaml", watchlist)
    (candidate,), (look,) = bench.candidates, bench.looks
    assert (candidate.key, candidate.symbol, candidate.has_entry) == ("widget-ag", "WID.DE", True)
    assert (look.verdict, look.second_agrees, look.sources) == ("promote", True, 1)
    assert bench.limits == SelectionLimits(enabled=False, target=37, min=34, max=40, outside=5)


def test_without_files_the_selection_is_off(tmp_path: Path, watchlist: Watchlist) -> None:
    bench = load_bench(tmp_path / "none", tmp_path / "none.yaml", watchlist)
    assert (bench.candidates, bench.limits.enabled) == ((), False)


def test_the_allowed_markets_are_those_of_the_list_unless_named(
    tmp_path: Path, watchlist: Watchlist
) -> None:
    named = bench_of(tmp_path, watchlist, example(), mics=["XETR", "XNYS", "XBUD"])
    todays = load_bench(tmp_path / "none", tmp_path / "none.yaml", watchlist)
    assert {n.value for n in named.names if n.kind == "market"} == {"DE", "", "BD"}
    assert {n.value for n in todays.names if n.kind == "market"} == {""}


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"entry": None}, "a promote needs the watchlist entry"),
        ({"buyable": None}, "does it offer the share"),
        ({"yahoo": "WID.F"}, "entry is listed as WID.DE"),
        ({"looks": TWICE}, "oldest first, at most one a day"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_a_bad_candidate_file_is_refused(
    tmp_path: Path, watchlist: Watchlist, changes: Fields, problem: str
) -> None:
    with pytest.raises(ProviderError, match=problem):
        bench_of(tmp_path, watchlist, example() | changes)


def test_the_entrys_slug_is_the_files_name(tmp_path: Path) -> None:
    path = tmp_path / "other.yaml"
    path.write_text(yaml.safe_dump(example()), encoding="utf-8")
    with pytest.raises(ProviderError, match="not the file's name"):
        load_entry(tmp_path, "other")


@pytest.mark.parametrize(
    ("controls", "problem"),
    [({"min": 41}, "must be in that order"), ({"mics": ["XXXX"]}, "mics we do not follow: XXXX")],
)
def test_bad_controls_are_refused(
    tmp_path: Path, watchlist: Watchlist, controls: Fields, problem: str
) -> None:
    with pytest.raises(ProviderError, match=problem):
        bench_of(tmp_path, watchlist, example(), **controls)


def test_the_job_reports_a_bad_file_and_writes_nothing(watchlist: Watchlist) -> None:
    def load(_watchlist: Watchlist) -> Bench:
        msg = "widget-ag.yaml: bad"
        raise ProviderError(msg)

    def write(_bench: Bench) -> int:
        raise AssertionError

    report = CandidatesJob(load, write).run(watchlist)
    assert report.failed == {"candidates": "widget-ag.yaml: bad"}


# ---------------------------------------------------------------- a bench in the store
def figures(symbol: str, *, ebitda: float = 100.0, **changes: object) -> ListingFigures:
    """Build a profitable listing worth EUR 1bn, whose EV/EBITDA is 1000 / ebitda."""
    listing = ListingFigures(
        symbol=symbol, slug=None, name=symbol, as_of=TODAY, ccy="EUR", fin_ccy="EUR",
        market_cap=1e9, ebitda=ebitda * 1e6, debt=0.0, cash=0.0, net_income=50e6, revenue=5e8,
        change_52w=None, source="t",
    )  # fmt: skip
    return listing.model_copy(update=changes)


def set_controls(
    store: Store,
    *names: tuple[str, str],
    target: int = 2,
    smallest: int = 1,
    largest: int = 3,
    outside: int = 1,
) -> None:
    """Write the owner's controls; the US market (no suffix) is always allowed."""
    store.query("DELETE FROM raw_selection")
    store.query("DELETE FROM raw_selection_names")
    store.query(
        "INSERT INTO raw_selection VALUES (TRUE, ?, ?, ?, now(), ?)",
        [target, smallest, largest, outside],
    )
    for kind, value in (("market", ""), ("followed", "L"), *names):
        store.query("INSERT INTO raw_selection_names VALUES (?, ?, now())", [kind, value])


def add_candidate(  # noqa: PLR0913
    store: Store,
    symbol: str,
    *,
    verdict: str = "promote",
    agrees: bool | None = True,
    looked: date = TODAY - timedelta(days=5),
    next_results: date | None = None,
    industry: str = "widgets",
    buyable: bool | None = True,
) -> None:
    key = symbol.lower().replace(".", "-")
    store.query(
        "INSERT INTO raw_candidates VALUES (?, ?, ?, ?, 'peer', TRUE, now(), ?)",
        [key, symbol, symbol, industry, buyable],
    )
    store.query(
        "INSERT INTO raw_candidate_looks VALUES (?, ?, ?, 'Cheap.', 'Risk.', ?, 1, ?, ?, 'n', "
        "now())",
        [key, looked, verdict, next_results, looked, agrees],
    )


@pytest.fixture
def bench(loaded: Store, tmp_path: Path) -> Store:
    """ACME's industry with peers A (5x EBITDA), B (10x) and C (20x): only A is cheap."""
    with_industry(loaded, tmp_path)
    loaded.upsert_listing_figures([figures("A", ebitda=200), figures("B"), figures("C", ebitda=50)])
    set_controls(loaded)
    return loaded


def screen(store: Store) -> dict[str, Row]:
    rows = store.query("SELECT * FROM candidate_screen")
    return {str(row["symbol"]): row for row in rows}


def test_the_screen_ranks_what_is_cheap_against_its_peers(bench: Store) -> None:
    rows = screen(bench)
    assert rows["A"]["relative_pct"] == pytest.approx(-50.0)
    assert (rows["A"]["problem"], rows["A"]["rank"], rows["A"]["shortlisted"]) == (None, 1, True)
    assert rows["B"]["problem"] == "not cheap against its peers"
    assert (rows["B"]["rank"], rows["B"]["shortlisted"]) == (None, False)


def test_a_company_cheap_only_on_its_annual_report_counts_at_its_trailing_price(
    bench: Store, tmp_path: Path
) -> None:
    typed = {"value_source_url": "https://example.com/report", "value_as_of": "2025-12-31"}
    peers = [
        {"name": n, "yahoo": n, "value": value} | typed
        for n, value in (("A", 2.0), ("B", 10.0), ("C", 20.0))
    ]
    with_industry(bench, tmp_path, peers=peers)
    bench.upsert_listing_figures([figures("A", ebitda=125)])
    row = screen(bench)["A"]
    assert (row["multiple"], row["relative_pct"]) == (pytest.approx(8.0), pytest.approx(-20.0))


def test_a_profitable_company_ranks_before_a_cheaper_one_that_earns_nothing(bench: Store) -> None:
    add_candidate(bench, "NEW")
    earns_nothing = figures("A", ebitda=200).model_copy(update={"net_income": -1.0, "cash": 1e6})
    bench.upsert_listing_figures([earns_nothing, figures("NEW", ebitda=125)])
    rows = screen(bench)
    assert (rows["A"]["relative_pct"], rows["NEW"]["relative_pct"]) == (
        pytest.approx(-50, abs=1), pytest.approx(-20),
    )  # fmt: skip
    assert (rows["NEW"]["rank"], rows["A"]["rank"]) == (1, 2)


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"market_cap": 1e8}, "too small"),
        ({"net_income": -1.0}, "neither profitable nor funded"),
        ({"net_income": -1.0, "cash": 1e6}, None),
        ({"market_cap": 3e8, "ebitda": 1e8, "debt": 4.1e8}, "too much debt"),
        ({"ebitda": None}, "no multiple to compare"),
    ],
)
def test_the_screen_says_why_a_company_is_no_candidate(
    bench: Store, changes: Fields, problem: str | None
) -> None:
    dear = {"market_cap": 9e9}
    bench.upsert_listing_figures(
        [
            figures("A", ebitda=200).model_copy(update=changes),
            figures("B", **dear),
            figures("C", **dear),
        ]
    )
    assert screen(bench)["A"]["problem"] == problem


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({"long_term": "headwind"}, "its industry faces a headwind"),
        ({"hype": "peak"}, "its industry is at a hype peak"),
        ({"companies": ["acme", "euro-co", "third"]}, "its industry is full"),
    ],
)
def test_the_industrys_readings_and_room_count(
    bench: Store, tmp_path: Path, fields: Fields, problem: str
) -> None:
    readings = {
        key: _reading(str(value)) if key != "companies" else value for key, value in fields.items()
    }
    bench.sync_companies([make_company(s) for s in ("acme", "euro-co", "third")])
    with_industry(bench, tmp_path, **readings)
    assert screen(bench)["A"]["problem"] == problem


def _reading(level: str) -> Fields:
    return {
        "level": level, "summary": "s", "reviewed": "2026-10-01",
        "evidence": [{"claim": "c", "date": "2026-09-01", "source_url": "https://example.com"}],
    }  # fmt: skip


def test_a_listing_on_a_market_we_do_not_follow_is_no_candidate(bench: Store) -> None:
    bench.query("DELETE FROM raw_selection_names")
    assert screen(bench)["A"]["problem"] == "on a market we do not follow"


# ---------------------------------------------------------------- companies not on offer yet
def on_offer_elsewhere(store: Store, *symbols: str, buyable: bool | None = False) -> None:
    """Add agreed candidates in London, which the owner's broker does not cover."""
    for symbol in symbols:
        add_candidate(store, symbol, buyable=buyable)
    store.upsert_listing_figures([figures(symbol, ebitda=200) for symbol in symbols])


@pytest.mark.parametrize(
    ("answer", "buyable", "checked"),
    [(None, False, False), (False, False, True), (True, True, True)],
)
def test_what_the_broker_offers_is_guessed_from_the_market_until_checked(
    bench: Store,
    answer: bool | None,  # noqa: FBT001
    buyable: bool,  # noqa: FBT001
    checked: bool,  # noqa: FBT001
) -> None:
    on_offer_elsewhere(bench, "X.L", buyable=answer)
    row = screen(bench)["X.L"]
    assert (row["problem"], row["buyable"], row["buyable_checked"]) == (None, buyable, checked)


def test_without_places_for_them_companies_not_on_offer_are_no_candidates(bench: Store) -> None:
    on_offer_elsewhere(bench, "X.L")
    set_controls(bench, outside=0)
    assert "no place is kept" in str(screen(bench)["X.L"]["problem"])


def test_at_most_two_first_looks_a_round_go_to_companies_not_on_offer(bench: Store) -> None:
    symbols = ("W.L", "X.L", "Y.L", "Z.L")
    on_offer_elsewhere(bench, *symbols)
    bench.query("DELETE FROM raw_candidate_looks")
    rows = screen(bench)
    assert sum(bool(rows[symbol]["shortlisted"]) for symbol in symbols) == 2
    assert rows["A"]["shortlisted"] is True


def test_a_company_not_on_offer_takes_a_place_of_its_own_and_displaces_nobody(
    bench: Store,
) -> None:
    on_offer_elsewhere(bench, "X.L", "Y.L")
    with_reviews(bench, "euro-co", (200, "weakened"))
    set_controls(bench, largest=2)
    assert moves(bench) == [
        ("added", "x-l", "candidate", None),
        ("added", "y-l", "candidate", "every place for companies you cannot buy yet is taken"),
    ]


def test_a_company_on_offer_comes_first(bench: Store) -> None:
    on_offer_elsewhere(bench, "X.L")
    add_candidate(bench, "A")
    set_controls(bench, target=3)
    assert [m.key for m in read_plan(bench).moves] == ["a", "x-l"]
    assert "your broker does not offer it yet" in read_plan(bench).lines()[1]


def test_a_company_not_on_offer_does_not_count_towards_the_size(
    bench: Store, watchlist: Watchlist
) -> None:
    acme, euro = watchlist.companies
    bench.sync_companies([acme, euro.model_copy(update={"buyable": False})])
    add_candidate(bench, "A")
    with_reviews(bench, "euro-co", (200, "weakened"))
    assert moves(bench) == [("added", "a", "candidate", None)]


def test_a_company_not_on_offer_leaves_whatever_the_lists_size(
    bench: Store, watchlist: Watchlist
) -> None:
    acme, euro = watchlist.companies
    bench.sync_companies([acme, euro.model_copy(update={"buyable": False})])
    with_reviews(bench, "euro-co", (5, "mixed"), leaving=True)
    assert moves(bench) == [("retired", "euro-co", "drastic_change", None)]


def test_an_entry_carries_what_the_broker_offers(tmp_path: Path) -> None:
    for buyable in (True, False):
        content = example() | {"buyable": buyable}
        (tmp_path / "widget-ag.yaml").write_text(yaml.safe_dump(content), encoding="utf-8")
        assert load_entry(tmp_path, "widget-ag").buyable is buyable


def test_blocked_listed_and_recently_retired_companies_are_left_out(
    bench: Store, watchlist: Watchlist
) -> None:
    set_controls(bench, ("blocked", "A"))
    gone = RetiredCompany(
        **make_company("b").model_dump(), retired_on=days_ago(30), reason="It left"
    )
    joined = (*watchlist.companies, make_company("c"))
    bench.sync_watchlist(Watchlist(companies=joined, retired=(gone,)))
    assert screen(bench) == {}


@pytest.mark.parametrize(
    ("looked", "next_results", "stands"),
    [
        (TODAY - timedelta(days=89), None, True),
        (TODAY - timedelta(days=90), None, False),
        (TODAY - timedelta(days=5), TODAY, False),
    ],
)
def test_a_look_goes_stale_with_time_or_new_results(
    bench: Store,
    looked: date,
    next_results: date | None,
    stands: bool,  # noqa: FBT001
) -> None:
    add_candidate(bench, "A", looked=looked, next_results=next_results)
    row = screen(bench)["A"]
    assert (row["look_stands"], row["shortlisted"]) == (stands, not stands)


@pytest.mark.parametrize(("days", "left_out"), [(179, True), (180, False)])
def test_a_dropped_candidate_rests(bench: Store, days: int, left_out: bool) -> None:  # noqa: FBT001
    add_candidate(bench, "A", verdict="drop", looked=days_ago(days))
    assert ("A" not in screen(bench)) == left_out


def test_a_screened_company_that_is_no_peer_is_compared_with_the_trailing_median(
    bench: Store,
) -> None:
    add_candidate(bench, "NEW")
    bench.upsert_listing_figures([figures("NEW", ebitda=125)])
    assert screen(bench)["NEW"]["relative_pct"] == pytest.approx(-20.0)


# ---------------------------------------------------------------- holding a place
def with_reviews(
    store: Store,
    slug: str,
    *reviews: tuple[int, ThesisChange],
    passed: int | None = None,
    leaving: bool | None = None,
) -> None:
    """Reviews as (days ago, change), a check passed so long ago, and an exit on the last."""
    notes = [
        Review(slug=slug, date=days_ago(days), change=change, period=None, note="n",
               source_url=None, grounds_event=None)
        for days, change in reviews
    ]  # fmt: skip
    if leaving is not None:
        marked = {"exit_kind": "takeover", "exit_note": "The offer closed", "exit_agreed": leaving}
        notes[-1] = notes[-1].model_copy(update=marked)
    checks: tuple[Check, ...] = ()
    if passed is not None:
        checks = (
            Check(slug=slug, id="c", added=days_ago(300), question="q", due=None,
                  results_for=None, status="passed", result="r", judged=days_ago(passed)),
        )  # fmt: skip
    note = ResearchNote(
        slug=slug, thesis="t", reviews=tuple(notes), grounds=(), checks=checks, challenges=(),
        events=(),
    )  # fmt: skip
    store.replace_research(slug, [note])


def with_results(store: Store, slug: str, *days: int) -> None:
    events = [
        CalendarEvent(slug=slug, source="yahoo", kind="results", date=days_ago(d), title="Q",
                      confirmed=False, url=None)
        for d in days
    ]  # fmt: skip
    store.replace_upcoming_calendar(slug, "yahoo", events, date(2020, 1, 1))


def standing(store: Store, slug: str = "acme") -> Row:
    (row,) = store.query("SELECT * FROM watchlist_standing WHERE slug = ?", [slug])
    return row


LONG_WEAKENED: tuple[tuple[int, ThesisChange], ...] = (
    (400, "strengthened"),
    (200, "weakened"),
    (100, "weakened"),
    (10, "unchanged"),
)


def test_a_thesis_weakened_through_two_reports_costs_the_place(loaded: Store) -> None:
    with_reviews(loaded, "acme", *LONG_WEAKENED)
    with_results(loaded, "acme", 150, 60)
    row = standing(loaded)
    assert (row["rule"], row["weakened_since"]) == ("does_not_perform", days_ago(200))
    assert "through 2 results reports" in str(row["reason"])


@pytest.mark.parametrize(
    ("reviews", "results", "passed"),
    [
        (LONG_WEAKENED, (150,), None),  # one report only
        (LONG_WEAKENED, (150, 60), 50),  # a check passed since
        (((400, "weakened"), (170, "mixed"), (160, "weakened")), (150, 60), None),  # not in a row
        (((170, "weakened"),), (150, 60), None),  # not long enough on the list
    ],
)
def test_a_weakened_thesis_keeps_its_place_until_it_lasts(
    loaded: Store,
    reviews: Sequence[tuple[int, ThesisChange]],
    results: Sequence[int],
    passed: int | None,
) -> None:
    with_reviews(loaded, "acme", *reviews, passed=passed)
    with_results(loaded, "acme", *results)
    assert standing(loaded)["rule"] is None


@pytest.mark.parametrize(("agreed", "rule"), [(True, "drastic_change"), (False, None)])
def test_a_drastic_change_needs_the_second_opinion_but_no_time(
    loaded: Store,
    agreed: bool,  # noqa: FBT001
    rule: str | None,
) -> None:
    with_reviews(loaded, "acme", (5, "mixed"), leaving=agreed)
    row = standing(loaded)
    assert row["rule"] == rule
    assert row["reason"] == ("Takeover: The offer closed" if rule else None)


def with_trend(store: Store, *logged: tuple[int, float]) -> None:
    for days, points in logged:
        store.query(
            "INSERT INTO score_part_log VALUES (?, 'acme', 'long_term', ?, 0.05, NULL, 4, now())",
            [days_ago(days), points],
        )


@pytest.mark.parametrize(
    ("trend", "rule"),
    [
        (((200, -2.0), (10, -2.0)), "industry"),
        (((200, -2.0), (100, -1.0), (10, -2.0)), None),  # it was better in between
    ],
)
def test_an_industry_in_lasting_decline_costs_the_place(
    loaded: Store, tmp_path: Path, trend: Sequence[tuple[int, float]], rule: str | None
) -> None:
    with_industry(loaded, tmp_path, long_term=_reading("strong_headwind"))
    with_reviews(loaded, "acme", (300, "first review"))
    with_trend(loaded, *trend)
    assert standing(loaded)["rule"] == rule


def test_a_company_the_selection_brought_back_starts_its_time_anew(loaded: Store) -> None:
    with_reviews(loaded, "acme", *LONG_WEAKENED)
    with_results(loaded, "acme", 150, 60)
    loaded.log_change(change("acme", "added", 20))
    row = standing(loaded)
    assert (row["days_on_list"], row["rule"]) == (20, None)


# ---------------------------------------------------------------- the plan
def change(slug: str, kind: ListChangeKind, days: int, rule: str = "candidate") -> ListChange:
    return ListChange(
        date=days_ago(days),
        slug=slug,
        name=slug,
        change=kind,
        rule=rule,
        reason="r",
    )


def moves(store: Store) -> list[tuple[str, str, str, str | None]]:
    return [(m.change, m.key, m.rule, m.held_back) for m in read_plan(store).moves]


def test_an_agreed_candidate_joins_a_list_below_its_target(bench: Store) -> None:
    add_candidate(bench, "A")
    set_controls(bench, target=3)
    assert moves(bench) == [("added", "a", "candidate", None)]


@pytest.mark.parametrize(
    ("verdict", "agrees"), [("promote", None), ("promote", False), ("watch", True)]
)
def test_a_candidate_waits_for_a_promote_and_an_agreeing_second_opinion(
    bench: Store,
    verdict: str,
    agrees: bool | None,  # noqa: FBT001
) -> None:
    add_candidate(bench, "A", verdict=verdict, agrees=agrees)
    assert moves(bench) == []


def test_past_the_target_a_new_company_takes_the_weakest_ones_place(bench: Store) -> None:
    add_candidate(bench, "A")
    with_reviews(bench, "acme", (200, "mixed"))
    with_reviews(bench, "euro-co", (200, "weakened"))
    plan = read_plan(bench)
    assert [(m.change, m.key, m.rule) for m in plan.moves] == [
        ("added", "a", "candidate"), ("retired", "euro-co", "displaced"),
    ]  # fmt: skip
    assert plan.moves[0].replaces == "euro-co"


@pytest.mark.parametrize(("largest", "held_back"), [
    (3, None), (2, "the list is full and no company may be displaced"),
])  # fmt: skip
def test_with_nobody_to_displace_the_list_grows_to_its_largest_size(
    bench: Store, largest: int, held_back: str | None
) -> None:
    add_candidate(bench, "A")
    set_controls(bench, largest=largest)
    assert moves(bench) == [("added", "a", "candidate", held_back)]


def test_a_company_leaves_by_its_rule(bench: Store) -> None:
    with_reviews(bench, "acme", (5, "mixed"), leaving=True)
    assert moves(bench) == [("retired", "acme", "drastic_change", None)]


def test_a_held_or_pinned_company_stays(bench: Store) -> None:
    with_reviews(bench, "acme", (5, "mixed"), leaving=True)
    set_controls(bench, ("pinned", "acme"))
    assert moves(bench) == [("retired", "acme", "drastic_change", "you pinned it")]
    bench.query(
        "INSERT INTO raw_trades VALUES ('t', 0, 'acme', '2026-10-01', 'buy', 1, 10, 'USD', 0, "
        "1.1, NULL, now())"
    )
    assert moves(bench) == [
        ("retired", "acme", "drastic_change", "you hold it, so it is your call")
    ]


def test_the_list_never_shrinks_below_its_smallest_size(bench: Store) -> None:
    with_reviews(bench, "acme", (5, "mixed"), leaving=True)
    set_controls(bench, smallest=2)
    ((_, _, _, held_back),) = moves(bench)
    assert held_back == "the list is at its smallest size"


@pytest.mark.parametrize(
    ("logged", "held_back"),
    [
        ((change("x", "added", 1), change("y", "added", 1)), "one round"),
        (tuple(change(s, "added", 20) for s in "wxyz"), "one month"),
        (tuple(change(s, "added", 1, "owner") for s in "wxyz"), None),
    ],
)
def test_changes_are_rationed(
    bench: Store, logged: Sequence[ListChange], held_back: str | None
) -> None:
    add_candidate(bench, "A")
    set_controls(bench, target=3)
    for entry in logged:
        bench.log_change(entry)
    ((_, _, _, waits),) = moves(bench)
    assert (waits is None) if held_back is None else (held_back in str(waits))


def test_the_tool_shows_the_plan_the_screen_and_the_standing(bench: Store) -> None:
    add_candidate(bench, "A")
    bench.log_change(change("x", "added", 40))
    shown = candidates_of(bench)
    assert shown["enabled"] is True
    lists = [cast("list[Row]", shown[key]) for key in ("plan", "candidates", "standing", "recent")]
    assert [len(rows) for rows in lists] == [
        1, 1, 2, 1,
    ]  # fmt: skip


# ---------------------------------------------------------------- carrying it out
@dataclass
class FakeLive:
    """Record what the selection asks of ``wl.live``; refuse the slugs given."""

    refused: set[str] = field(default_factory=set[str])
    calls: list[tuple[str, str, str]] = field(default_factory=list[tuple[str, str, str]])

    def _call(self, kind: str, slug: str, why: live.Why) -> None:
        if slug in self.refused:
            msg = f"no prices for {slug}"
            raise live.ChangeRefusedError(msg)
        self.calls.append((kind, slug, why.rule))

    def add(self, _settings: Settings, company: Company, *, why: live.Why) -> None:
        self._call("add", company.slug, why)

    def retire(self, _settings: Settings, slug: str, why: live.Why) -> None:
        self._call("retire", slug, why)

    def reinstate(self, _settings: Settings, slug: str, why: live.Why) -> None:
        self._call("reinstate", slug, why)

    def set_buyable(self, _settings: Settings, slug: str, *, buyable: bool, today: date) -> None:
        self.calls.append(("buyable" if buyable else "not buyable", slug, str(today)))


@pytest.fixture
def fake_live(monkeypatch: pytest.MonkeyPatch) -> FakeLive:
    fake = FakeLive()
    monkeypatch.setattr(live, "add_company", fake.add)
    monkeypatch.setattr(live, "retire_company", fake.retire)
    monkeypatch.setattr(live, "reinstate_company", fake.reinstate)
    monkeypatch.setattr(live, "set_buyable", fake.set_buyable)
    return fake


def move(
    kind: ListChangeKind,
    key: str,
    rule: str,
    replaces: str | None = None,
    held_back: str | None = None,
) -> Move:
    return Move(
        change=kind,
        key=key,
        name=key,
        rule=rule,
        reason="r",
        replaces=replaces,
        held_back=held_back,
    )


SWAP = (
    move("added", "widget-ag", "candidate", replaces="acme"),
    move("retired", "acme", "displaced"),
    move("retired", "euro-co", "industry", held_back="you hold it, so it is your call"),
)


@pytest.fixture
def ready(settings: Settings) -> Settings:
    """Write a watchlist of two and the example candidate's file."""
    settings.candidates_dir.mkdir()
    entry = (ROOT / "candidates.example" / "widget-ag.yaml").read_text()
    (settings.candidates_dir / "widget-ag.yaml").write_text(entry)
    companies = [make_company(s).model_dump(exclude_none=True) for s in ("acme", "euro-co")]
    settings.watchlist_path.write_text(yaml.safe_dump({"companies": companies}))
    return settings


def test_the_new_company_joins_before_the_displaced_one_leaves(
    ready: Settings, fake_live: FakeLive
) -> None:
    outcome = apply_plan(ready, Plan(enabled=True, moves=SWAP), TODAY)
    assert fake_live.calls == [
        ("add", "widget-ag", "candidate"), ("retire", "acme", "displaced"),
    ]  # fmt: skip
    assert (len(outcome.results), outcome.failed) == (2, ())


def test_a_failed_add_leaves_the_displaced_company_in_place(
    ready: Settings, fake_live: FakeLive
) -> None:
    fake_live.refused.add("widget-ag")
    outcome = apply_plan(ready, Plan(enabled=True, moves=SWAP), TODAY)
    assert fake_live.calls == []
    assert outcome.lines() == ["failed: widget-ag: no prices for widget-ag"]


def test_a_retired_company_that_is_picked_again_is_reinstated(
    ready: Settings, fake_live: FakeLive
) -> None:
    listed = yaml.safe_load(ready.watchlist_path.read_text())
    entry = load_entry(ready.candidates_dir, "widget-ag").model_dump(exclude_none=True)
    listed["retired"] = [entry | {"retired_on": date(2026, 1, 1), "reason": "It left"}]
    ready.watchlist_path.write_text(yaml.safe_dump(listed))
    apply_plan(ready, Plan(enabled=True, moves=SWAP[:1]), TODAY)
    assert fake_live.calls == [
        ("reinstate", "widget-ag", "candidate"), ("buyable", "widget-ag", str(TODAY)),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("enabled", "calls", "says"),
    [(False, 0, "the selection is off"), (True, 2, "done:")],
)
def test_wl_select_applies_only_when_enabled(  # noqa: PLR0913, PLR0917
    ready: Settings,
    fake_live: FakeLive,
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,  # noqa: FBT001
    calls: int,
    says: str,
) -> None:
    def plan_of(_settings: Settings) -> Plan:
        return Plan(enabled=enabled, moves=SWAP)

    def no_build(_settings: Settings) -> None:
        pass

    monkeypatch.setattr(cli, "Settings", lambda: ready)
    monkeypatch.setattr(cli, "rebuild", no_build)
    monkeypatch.setattr(selection, "plan_of", plan_of)
    result = CliRunner().invoke(cli.app, ["select", "--apply"])
    assert says in result.stdout
    assert "(waits: you hold it" in result.stdout
    assert len(fake_live.calls) == calls


def test_an_empty_plan_says_so() -> None:
    assert Plan(enabled=True, moves=()).lines() == ["nothing would join or leave"]


def test_a_bench_replaces_the_one_before(loaded: Store) -> None:
    look = CandidateLook(
        key="a", date=TODAY, verdict="watch", case_for="c", risks="r", next_results=None,
        sources=1, second_date=None, second_agrees=None, second_note=None,
    )  # fmt: skip
    candidate = Candidate(
        key="a",
        symbol="A",
        name="A",
        industry="widgets",
        found_by="peer",
        has_entry=False,
        buyable=None,
    )
    limits = SelectionLimits(enabled=False, target=3, min=1, max=4, outside=0)
    names = (SelectionName(kind="market", value=""),)
    for candidates in ((candidate,), ()):
        looks = (look,) if candidates else ()
        loaded.replace_bench(Bench(candidates, looks, limits, names))
    assert loaded.figure_symbols() == []
    assert loaded.query("SELECT target FROM raw_selection") == [{"target": 3}]


def test_today_is_the_newest_close(loaded: Store) -> None:
    loaded.upsert_prices([
        PriceBar(slug="acme", date=TODAY + timedelta(days=10), open=None, high=None, low=None,
                 close=1.0, volume=None, ccy="USD", source="t")
    ])  # fmt: skip
    with_reviews(loaded, "acme", (10, "first review"))
    assert standing(loaded)["days_on_list"] == 20
