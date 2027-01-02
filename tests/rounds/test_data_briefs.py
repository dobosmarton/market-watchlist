"""A data brief's lines on consensus, surprises, short interest, trials and series.

Each is written only for a company the store has the data on.
"""

from datetime import date

import pytest

from wl.config import Company, Listing, Sources
from wl.rounds import data_briefs as brief
from wl.rounds.closes import Close
from wl.rounds.values import Fields

AS_OF = date(2030, 3, 14)
MONTH_BEFORE = date(2030, 2, 12)
RESULTS_DAY = date(2030, 1, 29)
PRIOR_SETTLEMENT = date(2030, 2, 13)
COMPLETION = date(2030, 4, 30)
UPDATED = date(2030, 3, 1)
AFTER = date(2030, 3, 7)  # where the brief starts: the close the previous review used
SPONSOR = "Acme Biosciences, Inc."


def estimate(
    measure: str, period: str, avg: float, *, analysts: int = 18, revision: float | None = None
) -> Fields:
    return {
        "slug": "acme", "as_of": AS_OF, "measure": measure, "period": period, "avg": avg,
        "analysts": analysts, "growth_pct": 10.0, "ccy": "USD", "revision_pct": revision,
        "revision_since": MONTH_BEFORE if revision is not None else None,
    }  # fmt: skip


CONSENSUS = (
    estimate("revenue", "0y", 2.2e9, revision=5.0),
    estimate("revenue", "+1y", 2.42e9, analysts=16),
    estimate("eps", "0y", 4.4, analysts=20, revision=-2.3),
    estimate("eps", "+1y", 4.84),
)


def surprise(*, results_date: date | None = RESULTS_DAY) -> Fields:
    return {
        "slug": "acme", "period_end": date(2029, 12, 31), "results_date": results_date,
        "eps_actual": 1.05, "eps_estimate": 1.0, "surprise_pct": 5.0,
    }  # fmt: skip


def short(*, days: float | None = 4.2, prior: date | None = PRIOR_SETTLEMENT) -> Fields:
    return {
        "slug": "acme", "settlement": date(2030, 2, 28), "shares_short": 1.2e6,
        "pct_float": 12.4, "days_to_cover": days, "prior_settlement": prior,
        "change_pct": 33.3 if prior else None,
    }  # fmt: skip


def trial(nct_id: str, **changes: object) -> Fields:
    """Give a trial's latest version, recruiting and first stored; `changes` sets the rest."""
    return {
        "slug": "acme", "nct_id": nct_id, "title": "A Study of AC-101 in Widget Syndrome",
        "phase": "Phase 2", "status": "RECRUITING", "primary_completion": COMPLETION,
        "primary_completion_actual": False, "results_posted": None, "last_update": UPDATED,
        "prior_primary_completion": None, "url": f"https://clinicaltrials.gov/study/{nct_id}",
        **changes,
    }  # fmt: skip


# a completed trial the registry last touched before the brief's start
OLD = trial(
    "NCT09000009", status="COMPLETED", primary_completion_actual=True,
    last_update=date(2029, 6, 1),
)  # fmt: skip


def a_series(
    *,
    name: str = "Copper",
    symbol: str = "HG=F",
    close: float | None = 2671.5,
    month: float | None = 4.2,
    quarter: float | None = 12.0,
) -> Fields:
    return {
        "slug": "acme", "industry": "widget-makers", "symbol": symbol, "name": name,
        "date": AS_OF if close is not None else None, "close": close, "ccy": "USD",
        "change_1m_pct": month, "change_3m_pct": quarter, "change_12m_pct": 38.5,
    }  # fmt: skip


def block(rows: tuple[Fields, ...]) -> list[str]:
    return brief.trials_block(SPONSOR, rows, AFTER)


# ---------------------------------------------------------------- consensus


def test_a_company_without_estimates_has_no_consensus_line() -> None:
    assert brief.consensus_line(()) is None


def test_the_consensus_line_gives_each_measure_and_year() -> None:
    assert brief.consensus_line(CONSENSUS) == (
        "- Consensus (Yahoo, 2030-03-14; not in the score): revenue this fiscal year 2.20bn USD "
        "(+10.0% on the year before, 18 analysts, revised +5.0% since 2030-02-12), next fiscal "
        "year 2.42bn USD (+10.0%, 16 analysts); EPS this fiscal year 4.40 USD (+10.0%, 20 "
        "analysts, revised -2.3% since 2030-02-12), next fiscal year 4.84 USD (+10.0%, 18 "
        "analysts)."
    )


def test_the_consensus_line_gives_revenue_below_a_billion_in_millions() -> None:
    line = brief.consensus_line((estimate("revenue", "0y", 850.04e6),))
    assert "revenue this fiscal year 850.0m USD" in (line or "")


def test_the_consensus_line_says_when_there_is_no_revision_yet() -> None:
    line = brief.consensus_line((estimate("eps", "0y", 4.4),))
    assert "18 analysts, no revision yet)" in (line or "")


def test_the_consensus_line_leaves_out_a_year_yahoo_does_not_give() -> None:
    line = brief.consensus_line((estimate("eps", "0y", 4.4),))
    assert "next fiscal year" not in (line or "")


def test_the_consensus_line_puts_revenue_before_eps() -> None:
    line = brief.consensus_line((estimate("eps", "0y", 4.4), estimate("revenue", "0y", 2.2e9)))
    assert (line or "").index("revenue") < (line or "").index("EPS")


# ---------------------------------------------------------------- last surprise


def test_a_company_without_a_surprise_has_no_surprise_line() -> None:
    assert brief.surprise_line(None) is None


def test_the_surprise_line_gives_the_quarter_and_its_results_day() -> None:
    assert brief.surprise_line(surprise()) == (
        "- Last surprise (Yahoo; not in the score): the quarter to 2029-12-31, reported "
        "2030-01-29: EPS 1.05 against 1.00 expected (+5.0%)."
    )


def test_the_surprise_line_says_when_the_results_day_is_not_in_the_calendar() -> None:
    line = brief.surprise_line(surprise(results_date=None))
    assert "2029-12-31, results day not in the calendar:" in (line or "")


# ---------------------------------------------------------------- short interest


def test_a_company_without_short_interest_has_no_short_interest_line() -> None:
    assert brief.short_line(None) is None


def test_the_short_interest_line_gives_the_float_cover_and_change() -> None:
    assert brief.short_line(short()) == (
        "- Short interest (Yahoo, settled 2030-02-28; not in the score): 12.4% of the float, "
        "4.2 days to cover; shares sold short +33.3% since 2030-02-13."
    )


def test_the_short_interest_line_says_when_no_earlier_settlement_is_stored() -> None:
    line = brief.short_line(short(prior=None))
    assert (line or "").endswith("; no earlier settlement stored.")


def test_the_short_interest_line_gives_a_missing_days_to_cover_as_n_a() -> None:
    line = brief.short_line(short(days=None))
    assert "days to cover n/a" in (line or "")


# ---------------------------------------------------------------- trials


def test_a_company_without_trials_has_no_trials_block() -> None:
    assert block(()) == []


def test_the_trials_heading_names_the_sponsor_and_counts_the_trials() -> None:
    assert block((trial("NCT09000001"), OLD))[0] == (
        "## Trials (ClinicalTrials.gov, lead sponsor Acme Biosciences, Inc.: 2 stored, 1 running)"
    )


def test_a_running_trial_gets_one_line() -> None:
    assert block((trial("NCT09000001"),))[2] == (
        "- NCT09000001, Phase 2, recruiting: A Study of AC-101 in Widget Syndrome. Primary "
        "completion 30 Apr 2030 (estimate); registry updated 1 Mar 2030. "
        "(https://clinicaltrials.gov/study/NCT09000001)"
    )


def test_a_finished_trial_unchanged_since_the_start_is_left_out() -> None:
    assert not any("NCT09000009" in line for line in block((trial("NCT09000001"), OLD)))


def test_a_finished_trial_updated_since_the_start_is_listed() -> None:
    done = trial(
        "NCT09000003", status="COMPLETED", primary_completion_actual=True,
        last_update=date(2030, 3, 10),
    )  # fmt: skip
    assert any("NCT09000003, Phase 2, completed:" in line for line in block((done,)))


def test_the_trials_are_listed_soonest_primary_completion_first() -> None:
    later = trial("NCT09000001", primary_completion=date(2031, 1, 31))
    sooner = trial("NCT09000002", primary_completion=date(2030, 6, 30))
    lines = block((later, sooner))
    assert [line[2:13] for line in lines[2:]] == ["NCT09000002", "NCT09000001"]


def test_a_trial_line_says_where_its_primary_completion_moved_from() -> None:
    moved = trial(
        "NCT09000005", primary_completion=date(2030, 6, 30),
        prior_primary_completion=date(2030, 3, 31),
    )  # fmt: skip
    assert "30 Jun 2030 (estimate), moved from 31 Mar 2030;" in block((moved,))[2]


def test_a_trial_line_gives_an_actual_completion_and_posted_results() -> None:
    done = trial(
        "NCT09000003", status="COMPLETED", primary_completion=date(2029, 4, 12),
        primary_completion_actual=True, results_posted=date(2030, 3, 2),
        last_update=date(2030, 3, 10),
    )  # fmt: skip
    assert "12 Apr 2029 (actual); results posted 2 Mar 2030; registry" in block((done,))[2]


def test_a_trial_line_leaves_out_a_missing_phase() -> None:
    assert block((trial("NCT09000001", phase=None),))[2].startswith("- NCT09000001, recruiting:")


def test_the_trials_block_says_when_nothing_runs_or_changed() -> None:
    assert block((OLD,))[2] == "- no running trials and no changes since 2030-03-07"


# ---------------------------------------------------------------- sector series


def test_a_company_whose_industry_has_no_series_has_no_series_block() -> None:
    assert brief.series_block(()) == []


def test_the_series_block_names_the_industry() -> None:
    assert brief.series_block((a_series(),))[0] == ("## Sector series (industry widget-makers)")


def test_a_series_line_gives_the_close_and_its_changes() -> None:
    assert brief.series_block((a_series(),))[2] == (
        "- Copper (HG=F): 2,671.50 USD on 2030-03-14; 1 month +4.2%, 3 months +12.0%, "
        "12 months +38.5%."
    )


def test_a_series_line_gives_a_change_without_its_full_window_as_n_a() -> None:
    assert "3 months n/a" in brief.series_block((a_series(quarter=None),))[2]


def test_a_series_whose_name_carries_its_symbol_is_not_named_twice() -> None:
    proxy = a_series(name="Widget makers fund (WDGT; proxy)", symbol="WDGT")
    assert brief.series_block((proxy,))[2].startswith("- Widget makers fund (WDGT; proxy): ")


def test_a_series_without_closes_says_so() -> None:
    assert (
        brief.series_block((a_series(close=None),))[2] == "- Copper (HG=F): no closes stored yet."
    )


# ---------------------------------------------------------------- the whole brief

COMPANY = Company(
    slug="acme", name="Acme Corp", group="Health", reporting_ccy="USD",
    listing=Listing(mic="XNAS", ticker="ACME", ccy="USD", yahoo="ACME"),
    sources=Sources(prices="yahoo", financials="sec"), trials_sponsor=SPONSOR,
)  # fmt: skip
VALUATION: Fields = {
    "price": 11.0, "price_date": AS_OF, "wk52_low": 8.0, "wk52_high": 12.0,
    "market_cap_eur": 1.5e9, "basis": "ttm", "fin_period_end": date(2029, 12, 31),
    "pe_ttm": None, "ev_ebitda": None, "fcf_yield_pct": None, "net_debt_ebitda": None,
}  # fmt: skip
PRICE: Fields = {
    "drawdown_pct": -8.3, "return_1m_pct": 4.0, "return_3m_pct": 9.0, "return_12m_pct": 20.0,
    "vs_sma50_pct": 3.0, "vs_sma200_pct": 7.0,
}  # fmt: skip
CLOSES = (Close(AFTER, 10.0), Close(AS_OF, 11.0))
START = brief.Start(previous_review=date(2030, 3, 8), since=AFTER)


def lines_of(facts: brief.Facts) -> list[str]:
    return brief.brief_of(COMPANY, START, AS_OF, facts).text.splitlines()


@pytest.fixture
def with_data() -> list[str]:
    facts = brief.Facts(
        VALUATION, PRICE, CLOSES, (), (), consensus=CONSENSUS, surprise=surprise(),
        short=short(), trials=(trial("NCT09000001"),), series=(a_series(),),
    )  # fmt: skip
    return lines_of(facts)


def test_the_new_lines_sit_between_the_ratios_and_the_signals(with_data: list[str]) -> None:
    starts = ("- Ratios", "- Consensus", "- Last surprise", "- Short interest", "## Trials",
              "## Sector series", "## Signals")  # fmt: skip
    found = [next(i for i, line in enumerate(with_data) if line.startswith(s)) for s in starts]
    assert found == sorted(found)


def test_a_brief_without_the_new_data_has_none_of_their_lines() -> None:
    lines = lines_of(brief.Facts(VALUATION, PRICE, CLOSES, (), ()))
    starts = ("- Consensus", "- Last surprise", "- Short interest", "## Trials", "## Sector")
    assert [line for line in lines if line.startswith(starts)] == []


@pytest.mark.parametrize(("market_cap", "shown"), [(1.5e9, "1.50 bn EUR."), (None, "n/a bn EUR.")])
def test_a_missing_market_cap_is_not_zero(market_cap: float | None, shown: str) -> None:
    valuation = {**VALUATION, "market_cap_eur": market_cap}
    (line,) = [
        line
        for line in lines_of(brief.Facts(valuation, PRICE, CLOSES, (), ()))
        if line.startswith("- Market cap")
    ]
    assert line.endswith(shown)
