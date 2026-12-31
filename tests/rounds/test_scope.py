"""A round's scope: each trigger firing and not, the 2-sigma rule, and the agents' brief."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from wl.rounds import closes, scope, scope_brief
from wl.store import Store

ROUND = date(2030, 3, 15)
PREVIOUS = date(2030, 3, 8)
WINDOW = scope.Window(start=PREVIOUS, end=ROUND)
INSIDE = date(2030, 3, 11)
BEFORE = date(2030, 3, 1)
AFTER = date(2030, 3, 18)
# a base close and the three after it, the last 6% above the base
SIX_PERCENT = [100.0, 101.0, 102.0, 106.0]


def signal(category: str, kind: str, *, day: date = INSIDE) -> scope.Signal:
    return scope.Signal(date=day, category=category, kind=kind, title=f"{kind} at acme")


def fires_on(name: scope.TriggerName, signals: list[scope.Signal]) -> bool:
    return scope.signal_trigger(name, signals, WINDOW) is not None


def check(*, due: date | None, status: str = "open", judged: date | None = None) -> scope.Check:
    return scope.Check(
        id="margin-target", question="Margin above 10%?", due=due, status=status,
        judged=judged,
    )  # fmt: skip


def event(*, day: date = INSIDE, confirmed: bool = True) -> scope.Event:
    return scope.Event(date=day, title="Capital markets day", confirmed=confirmed)


def daily(prices: list[float], *, last: date = date(2030, 3, 14)) -> list[closes.Close]:
    """One close a day, ending on `last`."""
    start = last - timedelta(days=len(prices) - 1)
    return [closes.Close(start + timedelta(days=i), price) for i, price in enumerate(prices)]


def zigzag(low: float, high: float, count: int) -> list[float]:
    return [low if i % 2 == 0 else high for i in range(count)]


def move_of(prices: list[float], days: int) -> closes.Move | None:
    """Measure the move over the last `days` closes of a series."""
    series = daily(prices)
    return closes.price_move(series, series[-1 - days], series[-1])


def company(
    slug: str, name: str, *triggers: scope.Trigger, move: closes.Move | None = None
) -> scope.CompanyScope:
    return scope.CompanyScope(
        slug=slug, name=name, tier=scope.FULL if triggers else scope.SKIP, triggers=triggers,
        previous_review=PREVIOUS, since=date(2030, 3, 7), base_close=10.0,
        snapshot=date(2030, 3, 14), snapshot_close=11.0, move=move, upcoming=(),
    )  # fmt: skip


def a_move(pct: float, *, bar: float = 5.0) -> closes.Move:
    return closes.Move(
        pct=pct, sigma_pct=bar / 2, bar_pct=bar, days=4, base_date=date(2030, 3, 7),
        base_close=10.0, snapshot_date=date(2030, 3, 14), snapshot_close=10.0 * (1 + pct / 100),
    )  # fmt: skip


@pytest.mark.parametrize(
    ("position", "fires"),
    [
        pytest.param(scope.Position(opened=date(2030, 1, 2)), True, id="held"),
        pytest.param(None, False, id="not held"),
    ],
)
def test_held_fires_only_for_a_company_with_a_position(
    position: scope.Position | None, *, fires: bool
) -> None:
    assert (scope.held(position) is not None) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("research", "review_due")], True, id="review due"),
        pytest.param([signal("research", "check_due")], False, id="another research row"),
        pytest.param([], False, id="no rows"),
    ],
)
def test_reported_fires_only_on_a_standing_review_due_signal(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("reported", signals) == fires


@pytest.mark.parametrize(
    ("checks", "fires"),
    [
        pytest.param([check(due=date(2030, 3, 12))], True, id="open and due before the round"),
        pytest.param([check(due=ROUND)], True, id="open and due on the round date"),
        pytest.param(
            [check(due=date(2030, 3, 12), status="passed", judged=ROUND)], True,
            id="judged in this round, so open when it began",
        ),
        pytest.param([check(due=AFTER)], False, id="due after the round"),
        pytest.param([check(due=None)], False, id="no due date"),
        pytest.param(
            [check(due=date(2030, 3, 12), status="passed", judged=date(2030, 3, 13))], False,
            id="judged before the round",
        ),
    ],
)  # fmt: skip
def test_check_due_fires_for_a_check_open_and_due_by_the_round_date(
    checks: list[scope.Check], *, fires: bool
) -> None:
    assert (scope.check_due(checks, ROUND) is not None) == fires


def test_check_due_names_the_check_ids() -> None:
    trigger = scope.check_due([check(due=date(2030, 3, 12))], ROUND)
    assert (trigger.check_ids if trigger else ()) == ("margin-target",)


@pytest.mark.parametrize(
    ("events", "fires"),
    [
        pytest.param([event()], True, id="confirmed research event in the window"),
        pytest.param([event(day=PREVIOUS)], True, id="on the previous review's date"),
        pytest.param([event(confirmed=False)], False, id="not confirmed"),
        pytest.param([event(day=BEFORE)], False, id="before the window"),
        pytest.param([event(day=AFTER)], False, id="after the round"),
    ],
)
def test_event_fires_for_a_confirmed_research_event_in_the_window(
    events: list[scope.Event], *, fires: bool
) -> None:
    assert (scope.event(events, WINDOW) is not None) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("filing", "current_report")], True, id="a current report"),
        pytest.param([signal("filing", "offering")], True, id="an offering"),
        pytest.param([signal("filing", "major_holder")], False, id="a routine kind"),
        pytest.param([signal("filing", "current_report", day=BEFORE)], False, id="before"),
        pytest.param([signal("insider", "insider_notice")], False, id="not a filing row"),
    ],
)
def test_filing_fires_for_a_filing_of_a_kind_that_is_not_routine(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("filing", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("insider", "insider_cluster")], True, id="a cluster of buys"),
        pytest.param([signal("insider", "insider_sale")], True, id="a sale above the limit"),
        pytest.param([signal("insider", "insider_buy")], False, id="one insider's buy"),
        pytest.param([signal("insider", "insider_sale", day=AFTER)], False, id="after the round"),
    ],
)
def test_insiders_fires_for_a_cluster_or_a_sale_in_the_window(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("insiders", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("score", "challenge_due")], True, id="challenge due"),
        pytest.param([signal("score", "buy")], False, id="another score row"),
        pytest.param([], False, id="no rows, as before plan 3"),
    ],
)
def test_verdict_fires_only_on_a_challenge_due_signal(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("verdict", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("estimates", "results_beat")], True, id="a beat"),
        pytest.param([signal("estimates", "results_miss")], True, id="a miss"),
        pytest.param([signal("estimates", "results_beat", day=BEFORE)], False, id="before"),
        pytest.param([signal("estimates", "estimates_cut")], False, id="a revision"),
    ],
)
def test_results_fires_for_a_beat_or_a_miss_in_the_window(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("results", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("estimates", "estimates_cut")], True, id="a cut"),
        pytest.param([signal("estimates", "estimates_raised")], True, id="a raise"),
        pytest.param([signal("estimates", "results_miss")], False, id="a results surprise"),
        pytest.param([], False, id="no rows"),
    ],
)
def test_consensus_fires_on_a_standing_revision_of_the_estimates(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("consensus", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("price", "short_interest_jump")], True, id="a jump"),
        pytest.param(
            [signal("price", "short_interest_high")], False,
            id="a standing high short interest",
        ),
        pytest.param([signal("price", "short_interest_jump", day=BEFORE)], False, id="before"),
    ],
)  # fmt: skip
def test_shorts_fires_for_a_jump_in_short_interest_in_the_window(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("shorts", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("trial", "trial_status")], True, id="a status change"),
        pytest.param([signal("trial", "trial_date_moved")], True, id="a moved completion"),
        pytest.param([signal("trial", "trial_results_posted")], True, id="results posted"),
        pytest.param([signal("trial", "trial_status", day=BEFORE)], False, id="before"),
        pytest.param(
            [signal("calendar", "event")], False, id="an estimated completion in the calendar"
        ),
    ],
)
def test_trial_fires_for_a_change_in_the_registry_in_the_window(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("trial", signals) == fires


@pytest.mark.parametrize(
    ("signals", "fires"),
    [
        pytest.param([signal("industry", "series_move")], True, id="a move"),
        pytest.param([signal("industry", "series_move", day=BEFORE)], False, id="before"),
        pytest.param([signal("price", "move_1m")], False, id="the company's own move"),
    ],
)
def test_series_fires_for_a_sector_series_move_in_the_window(
    signals: list[scope.Signal], *, fires: bool
) -> None:
    assert fires_on("series", signals) == fires


@pytest.mark.parametrize(
    ("previous_review", "fires"),
    [
        pytest.param(ROUND - timedelta(days=46), True, id="46 days old"),
        pytest.param(None, True, id="never reviewed"),
        pytest.param(ROUND - timedelta(days=45), False, id="45 days old"),
    ],
)
def test_stale_fires_when_the_last_review_is_over_45_days_old_or_missing(
    previous_review: date | None, *, fires: bool
) -> None:
    assert (scope.stale(previous_review, ROUND) is not None) == fires


@pytest.mark.parametrize(
    ("prices", "fires"),
    [
        pytest.param([*zigzag(100, 100.5, 41), 106.0], True, id="up 6% on a quiet series"),
        pytest.param([*zigzag(100, 100.5, 41), 94.0], True, id="down 6% on a quiet series"),
        pytest.param([*zigzag(100, 100.5, 41), 104.0], False, id="up 4% on a quiet series"),
    ],
)
def test_move_fires_from_5_percent_either_way(prices: list[float], *, fires: bool) -> None:
    assert (scope.moved(move_of(prices, 1)) is not None) == fires


@pytest.mark.parametrize(
    ("prices", "fires"),
    [
        pytest.param([*zigzag(100, 100.5, 300), *SIX_PERCENT], True, id="quiet series"),
        pytest.param([*zigzag(100, 108, 300), *SIX_PERCENT], False, id="volatile series"),
    ],
)
def test_a_6_percent_move_fires_only_where_it_is_beyond_2_sigma(
    prices: list[float], *, fires: bool
) -> None:
    assert (scope.moved(move_of(prices, 3)) is not None) == fires


def test_sigma_is_taken_over_windows_of_the_moves_own_length() -> None:
    # two-day returns of a 100/110 zigzag are all zero, one-day returns are not
    assert closes.return_sigma(zigzag(100, 110, 50), 2) == 0.0


def test_sigma_reads_only_the_last_250_closes() -> None:
    prices = [*zigzag(100, 150, 100), *zigzag(100, 100.5, 250), 106.0]
    move = move_of(prices, 3)
    assert (move.bar_pct if move else None) == closes.MIN_MOVE_PCT


def test_a_company_never_reviewed_has_no_move_to_compare() -> None:
    facts = scope.Facts(closes=tuple(daily(zigzag(10, 20, 200))))
    assert scope.assess("acme", "Acme", facts, ROUND).move is None


def test_the_base_close_is_the_last_one_before_the_previous_review() -> None:
    series = daily([10.0, 11.0, 12.0, 13.0], last=date(2030, 3, 9))
    base = closes.base_close(series, PREVIOUS, ROUND)
    assert base == closes.Close(date(2030, 3, 7), 11.0)


def test_the_snapshot_is_the_last_close_before_the_round_date() -> None:
    series = daily([10.0, 11.0, 12.0], last=ROUND)
    assert closes.snapshot_close(series, ROUND) == closes.Close(date(2030, 3, 14), 11.0)


def test_a_company_without_a_review_gets_a_base_about_three_months_back() -> None:
    series = daily([float(i) for i in range(200)], last=date(2030, 3, 14))
    base = closes.base_close(series, None, ROUND)
    assert (base.date if base else None) == ROUND - timedelta(days=closes.FIRST_REVIEW_DAYS)


@pytest.mark.parametrize(
    ("facts", "tier"),
    [
        pytest.param(scope.Facts(previous_review=PREVIOUS), scope.SKIP, id="nothing happened"),
        pytest.param(
            scope.Facts(previous_review=PREVIOUS, signals=(signal("filing", "offering"),)),
            scope.FULL, id="an offering was filed",
        ),
        pytest.param(
            scope.Facts(
                previous_review=PREVIOUS, signals=(signal("estimates", "results_miss"),)
            ),
            scope.FULL, id="results missed the estimate",
        ),
        pytest.param(
            scope.Facts(
                previous_review=PREVIOUS,
                signals=(signal("estimates", "estimates_raised"),),
            ),
            scope.FULL, id="the consensus was raised",
        ),
        pytest.param(
            scope.Facts(
                previous_review=PREVIOUS, signals=(signal("price", "short_interest_jump"),)
            ),
            scope.FULL, id="short interest jumped",
        ),
        pytest.param(
            scope.Facts(previous_review=PREVIOUS, signals=(signal("trial", "trial_status"),)),
            scope.FULL, id="a trial changed status",
        ),
        pytest.param(
            scope.Facts(
                previous_review=PREVIOUS,
                signals=(signal("industry", "series_move"),),
            ),
            scope.FULL, id="a sector series moved",
        ),
        pytest.param(
            scope.Facts(
                previous_review=PREVIOUS,
                signals=(signal("price", "short_interest_high"),),
            ),
            scope.SKIP, id="short interest stays high",
        ),
    ],
)  # fmt: skip
def test_a_company_is_full_exactly_when_a_trigger_holds(
    facts: scope.Facts, tier: scope.Tier
) -> None:
    assert scope.assess("acme", "Acme", facts, ROUND).tier == tier


def test_upcoming_lists_dated_items_in_the_week_after_the_round() -> None:
    facts = scope.Facts(
        previous_review=PREVIOUS,
        events=(event(day=AFTER), event(day=ROUND + timedelta(days=30))),
        checks=(check(due=AFTER),),
    )
    upcoming = scope.assess("acme", "Acme", facts, ROUND).upcoming
    assert [item.date for item in upcoming] == [AFTER, AFTER]


def test_checks_due_on_one_day_are_one_upcoming_item() -> None:
    facts = scope.Facts(previous_review=PREVIOUS, checks=(check(due=AFTER), check(due=AFTER)))
    upcoming = scope.assess("acme", "Acme", facts, ROUND).upcoming
    assert upcoming == (scope.Item(AFTER, "2 checks due"),)


def test_a_check_is_due_with_the_results_it_waits_for(noted: Store) -> None:
    on_the_day = scope.scope_of(noted, date(2027, 2, 12)).companies
    acme = next(c for c in on_the_day if c.slug == "acme")
    due = next(t for t in acme.triggers if t.name == "check_due")
    assert due.check_ids == ("cash-conversion", "q4-orders")


def test_a_scope_reads_back_from_its_file_unchanged(tmp_path: Path) -> None:
    written = scope.Scope(
        round_date=ROUND,
        companies=(
            company("acme", "Acme", scope.Trigger("move", move=a_move(-12.5)), move=a_move(-12.5)),
            company("euro-co", "Euro Co"),
        ),
    )
    path = tmp_path / "scope.json"
    scope.write_scope(written, path)
    assert scope.load_scope(path) == written


def test_the_brief_lists_holdings_first() -> None:
    plan = scope.Scope(
        round_date=ROUND,
        companies=(
            company("acme", "Acme", scope.Trigger("move", move=a_move(-30.0)), move=a_move(-30.0)),
            company("euro-co", "Euro Co", scope.Trigger("held")),
        ),
    )
    text = scope_brief.brief(plan)
    assert text.index("Euro Co") < text.index("Acme")


def test_the_brief_lists_moves_largest_first() -> None:
    plan = scope.Scope(
        round_date=ROUND,
        companies=(
            company("acme", "Acme", scope.Trigger("move", move=a_move(8.0)), move=a_move(8.0)),
            company("euro-co", "Euro Co", scope.Trigger("move", move=a_move(-20.0))),
        ),
    )
    text = scope_brief.brief(plan)
    assert text.index("Euro Co") < text.index("Acme")


def test_the_brief_gives_each_move_its_figure() -> None:
    plan = scope.Scope(
        round_date=ROUND,
        companies=(company("acme", "Acme", scope.Trigger("move", move=a_move(-12.5))),),
    )
    assert f"{scope_brief.MINUS}12.5%" in scope_brief.brief(plan)


def test_the_brief_names_untouched_companies_with_a_big_move_inside_their_range() -> None:
    quiet = company("acme", "Acme", move=a_move(6.0, bar=13.0))
    assert "Acme +6.0%" in scope_brief.brief(scope.Scope(round_date=ROUND, companies=(quiet,)))


def test_the_brief_names_an_untouched_move_that_reads_as_5_percent() -> None:
    quiet = company("acme", "Acme", move=a_move(-4.98, bar=13.0))
    brief = scope_brief.brief(scope.Scope(round_date=ROUND, companies=(quiet,)))
    assert f"Acme {scope_brief.MINUS}5.0%" in brief


@pytest.mark.parametrize(
    ("trigger", "group"),
    [
        pytest.param("results", "dated", id="results"),
        pytest.param("trial", "dated", id="trial"),
        pytest.param("consensus", "rest", id="consensus"),
        pytest.param("shorts", "rest", id="shorts"),
        pytest.param("series", "rest", id="series"),
    ],
)
def test_the_brief_lists_each_data_trigger_under_its_group(
    trigger: scope.TriggerName, group: scope_brief.Group
) -> None:
    found = scope.Trigger(trigger, items=(scope.Item(INSIDE, f"{trigger} at acme"),))
    plan = scope.Scope(round_date=ROUND, companies=(company("acme", "Acme", found),))
    assert scope_brief.GROUPS[group] in scope_brief.brief(plan)


def test_the_table_counts_the_companies_with_each_trigger() -> None:
    found = scope.Trigger("results", items=(scope.Item(INSIDE, "EPS 5% above the estimate"),))
    plan = scope.Scope(round_date=ROUND, companies=(company("acme", "Acme", found),))
    assert "results 1" in scope_brief.table(plan)


def test_the_brief_names_a_full_company_without_the_latest_close() -> None:
    late = scope.CompanyScope(
        slug="euro-co", name="Euro Co", tier=scope.FULL, triggers=(scope.Trigger("held"),),
        previous_review=PREVIOUS, since=date(2030, 3, 7), base_close=10.0,
        snapshot=date(2030, 3, 13), snapshot_close=10.0, move=None, upcoming=(),
    )  # fmt: skip
    plan = scope.Scope(round_date=ROUND, companies=(late, company("acme", "Acme")))
    assert "Euro Co has no 2030-03-14 close" in scope_brief.brief(plan)


def test_a_scope_in_full_leaves_out_the_untouched_companies() -> None:
    held = company("euro-co", "Euro Co", scope.Trigger("held"))
    plan = scope.Scope(round_date=ROUND, companies=(company("acme", "Acme"), held))
    assert plan.in_full().companies == (held,)
