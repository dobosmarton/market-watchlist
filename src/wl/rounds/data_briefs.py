"""Write one markdown data brief per company, for the agents that review it.

A brief starts from the company's own previous review: its base close is the last one before
that review, the close the review used (a company never reviewed starts about three months
back). Below the price and ratio lines it gives, each only for a company the store has it on:
Yahoo's consensus for this and next fiscal year, the last quarter's EPS surprise and the short
interest (all three context only, never in the score); the company's clinical trials that are
running or changed since the brief's start; and the sector series its industry file names.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

from wl.rounds.closes import FIRST_REVIEW_DAYS, closes_before
from wl.rounds.values import (
    BILLION,
    MILLION,
    by_slug,
    day,
    optional_day,
    optional_number,
    optional_text,
    text,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from wl.config import Company, Watchlist
    from wl.rounds.closes import Close
    from wl.rounds.scope import CompanyScope, Scope
    from wl.rounds.values import Fields
    from wl.store import Store

SOURCE_NAME = {"twelvedata": "Twelve Data", "yahoo": "Yahoo Finance", "euronext": "Euronext"}
CALENDAR_DAYS = 90  # calendar rows can lie far ahead, so only the next 90 days are listed
# Yahoo's consensus: the measures and fiscal years shown, in order, with their names
MEASURES = (("revenue", "revenue"), ("eps", "EPS"))
YEARS = (("0y", "this fiscal year"), ("+1y", "next fiscal year"))
REVISED_YEAR = "0y"  # the revision shown is this fiscal year's, the one the signals read
# the registry's statuses of a trial still under way
RUNNING = frozenset(
    {"NOT_YET_RECRUITING", "RECRUITING", "ENROLLING_BY_INVITATION", "ACTIVE_NOT_RECRUITING"}
)
SERIES_CHANGES = (
    ("1 month", "change_1m_pct"), ("3 months", "change_3m_pct"), ("12 months", "change_12m_pct"),
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Start:
    """Where a company's brief starts: its previous review and the close that review used."""

    previous_review: date | None
    since: date | None

    def after(self, until: date) -> date:
        """Return the day the brief's closes and events come after."""
        return self.since or self.previous_review or until - timedelta(days=FIRST_REVIEW_DAYS)


@dataclass(frozen=True, slots=True)
class Facts:
    """One company's rows from the store, read once for all companies."""

    valuation: Fields
    price: Fields
    closes: tuple[Close, ...]  # up to the snapshot close
    signals: tuple[Fields, ...] = ()
    held: tuple[Fields, ...] = ()
    consensus: tuple[Fields, ...] = ()  # marts.estimates, this and next fiscal year
    surprise: Fields | None = None  # marts.surprises, the latest quarter
    short: Fields | None = None  # marts.short_interest
    trials: tuple[Fields, ...] = ()  # marts.trials, each trial's latest version
    series: tuple[Fields, ...] = ()  # marts.series_moves of the company's industry


def write_briefs(store: Store, watchlist: Watchlist, scope: Scope, folder: Path) -> list[str]:
    """Write a brief for each company of the scope; return a line for each."""
    until = scope.round_date - timedelta(days=1)
    facts = read_facts(store, scope.round_date)
    scoped = {c.slug: c for c in scope.companies}
    if unpriced := [slug for slug in scoped if slug not in facts or not facts[slug].closes]:
        msg = f"no closes before {scope.round_date} for {', '.join(unpriced)}: refresh their prices"
        raise ValueError(msg)
    folder.mkdir(parents=True, exist_ok=True)
    briefs = {
        c.slug: brief_of(c, _start(scoped[c.slug]), until, facts[c.slug])
        for c in watchlist.companies
        if c.slug in scoped
    }
    for slug, brief in briefs.items():
        (folder / f"{slug}.md").write_text(brief.text, encoding="utf-8")
    return [brief.summary for brief in briefs.values()]


def _start(company: CompanyScope) -> Start:
    return Start(previous_review=company.previous_review, since=company.since)


def read_facts(store: Store, round_date: date) -> dict[str, Facts]:
    """Read every company's facts; the views are rebuilt on each query, so each is read once."""
    prices = _one_each(store.query("SELECT * FROM price_signals"))
    closes = closes_before(store, round_date)
    # research rows repeat the company's notes file, which the agents read themselves
    signals = by_slug(
        store.query(
            "SELECT slug, date, category, kind, title, url, standing FROM signals "
            "WHERE category <> 'research' AND date < ?::DATE + ?::INTEGER "
            "ORDER BY slug, standing, date DESC, category, kind, title",
            [round_date, CALENDAR_DAYS],
        )
    )
    held = by_slug(store.query("SELECT * FROM positions"))
    consensus = by_slug(
        store.query(
            "SELECT * FROM estimates WHERE period IN (?, ?) ORDER BY slug, measure, period",
            [period for period, _ in YEARS],
        )
    )
    # each company's latest quarter: the last of its rows, oldest first
    surprises = _one_each(store.query("SELECT * FROM surprises ORDER BY slug, period_end"))
    shorts = _one_each(store.query("SELECT * FROM short_interest"))
    trials = by_slug(store.query("SELECT * FROM trials WHERE latest ORDER BY slug, nct_id"))
    series = by_slug(
        store.query("""
            SELECT m.slug, s.* FROM series_moves AS s
            JOIN raw_industry_members AS m USING (industry) ORDER BY m.slug, s.symbol
        """)
    )
    return {
        slug: Facts(
            valuation=valuation, price=prices[slug], closes=closes.get(slug, ()),
            signals=signals.get(slug, ()), held=held.get(slug, ()),
            consensus=consensus.get(slug, ()), surprise=surprises.get(slug),
            short=shorts.get(slug), trials=trials.get(slug, ()), series=series.get(slug, ()),
        )
        for slug, valuation in _one_each(store.query("SELECT * FROM valuation")).items()
        if slug in prices
    }  # fmt: skip


def _one_each(rows: Sequence[Fields]) -> dict[str, Fields]:
    """Return each company's row, the last one where it has several."""
    return {text(row, "slug"): row for row in rows}


# ---------------------------------------------------------------- one brief
@dataclass(frozen=True, slots=True)
class Brief:
    text: str
    summary: str  # the line printed for it


def brief_of(company: Company, start: Start, until: date, facts: Facts) -> Brief:
    """Write out one company's brief."""
    after = start.after(until)
    base = next((c for c in reversed(facts.closes) if start.since and c.date <= start.since), None)
    snapshot = facts.closes[-1]
    change = (snapshot.close / base.close - 1) * 100 if base else None
    signals = [r for r in facts.signals if r["standing"] or day(r, "date") > after]
    context = (
        consensus_line(facts.consensus), surprise_line(facts.surprise), short_line(facts.short),
    )  # fmt: skip
    blocks = (
        trials_block(company.trials_sponsor, facts.trials, after), series_block(facts.series),
    )  # fmt: skip
    lines = [
        f"# {company.name} ({company.slug}): watchlist-data brief",
        "",
        *(_held_line(row) for row in facts.held),
        _listing_line(company),
        _snapshot_line(company, snapshot, facts.valuation),
        _base_line(company, start, base, change),
        _closes_line([c for c in facts.closes if c.date > after]),
        *_price_lines(company, facts),
        *(line for line in context if line is not None),
        *(line for block in blocks if block for line in ("", *block)),
        "",
        f"## Signals (events after {after}, and standing conditions)",
        "",
        *([_signal_line(row) for row in signals] or ["- none"]),
    ]
    return Brief(
        text="\n".join(lines) + "\n",
        summary=f"{company.slug} {snapshot.date} {fixed(change, 1)} {len(signals)}",
    )


def _held_line(position: Fields) -> str:
    return (
        f"- HELD: the owner has held shares since {position['opened']}; at the latest "
        f"close they are {fixed(optional_number(position, 'gain_pct'), 1)}% against their cost "
        f"({fixed(optional_number(position, 'gain_eur_pct'), 1)}% in EUR)."
    )


def _listing_line(company: Company) -> str:
    listing = company.listing
    return (
        f"- Listing: {listing.ticker} on {listing.mic}, ISIN {company.isin or 'n/a'}, quote "
        f"currency {listing.ccy}; reporting currency {company.reporting_ccy}. Price source in "
        f"watchlist-data: {SOURCE_NAME[company.sources.prices]} daily close."
    )


def _snapshot_line(company: Company, snapshot: Close, valuation: Fields) -> str:
    return (
        f"- Snapshot close (use this one): {fixed(snapshot.close)} {company.listing.ccy} on "
        f"{snapshot.date}. Latest close in the store: "
        f"{fixed(optional_number(valuation, 'price'))} on {valuation['price_date']}."
    )


def _base_line(company: Company, start: Start, base: Close | None, change: float | None) -> str:
    if base is None:
        return "- No base close."
    used = (
        f"the close the {start.previous_review} update used"
        if start.previous_review
        else "about three months before the snapshot; no earlier review"
    )
    return (
        f"- Close on {base.date} ({used}): {fixed(base.close)} {company.listing.ccy}; change to "
        f"the snapshot close: {fixed(change, 1)}%."
    )


def _closes_line(closes: Sequence[Close]) -> str:
    daily = ", ".join(f"{c.date:%m-%d} {fixed(c.close)}" for c in closes)
    return f"- Daily closes since then: {daily}."


def _price_lines(company: Company, facts: Facts) -> list[str]:
    """Write the year's range, the averages, the market cap and the ratios."""

    def of(row: Fields, key: str, digits: int = 1) -> str:
        return fixed(optional_number(row, key), digits)

    v, p = facts.valuation, facts.price
    market_cap = optional_number(v, "market_cap_eur")
    return [
        (
            f"- 52-week range: {of(v, 'wk52_low', 2)} to {of(v, 'wk52_high', 2)} "
            f"{company.listing.ccy}; drawdown from the high {of(p, 'drawdown_pct')}%; 1-month "
            f"return {of(p, 'return_1m_pct')}%, 3-month {of(p, 'return_3m_pct')}%, 12-month "
            f"{of(p, 'return_12m_pct')}%."
        ),
        (
            f"- Versus averages: {of(p, 'vs_sma50_pct')}% from the 50-day, "
            f"{of(p, 'vs_sma200_pct')}% from the 200-day."
        ),
        (
            "- Market cap (basic shares, or a newer cover page's count, x price): "
            f"{fixed(None if market_cap is None else market_cap / BILLION)} bn EUR."
        ),
        (
            f"- Ratios ({v['basis']} basis, financials to {v['fin_period_end']}): P/E "
            f"{of(v, 'pe_ttm')}, EV/EBITDA {of(v, 'ev_ebitda')}, FCF yield "
            f"{of(v, 'fcf_yield_pct')}%, net debt/EBITDA {of(v, 'net_debt_ebitda')}. Negative "
            "P/E or EV/EBITDA means not meaningful."
        ),
    ]


def _signal_line(row: Fields) -> str:
    standing = ", standing" if row["standing"] else ""
    link = f" ({row['url']})" if row["url"] else ""
    return f"- {row['date']} [{row['category']}/{row['kind']}{standing}] {row['title']}{link}"


# ---------------------------------------------------------------- what only some companies have
def consensus_line(rows: Sequence[Fields]) -> str | None:
    """Write Yahoo's consensus for this and next fiscal year, revenue first; None without it."""
    found = {(text(r, "measure"), text(r, "period")): r for r in rows}
    measures: list[str] = []
    for measure, name in MEASURES:
        years = [found[measure, period] for period, _ in YEARS if (measure, period) in found]
        estimates = [_estimate(r, first=not measures and i == 0) for i, r in enumerate(years)]
        measures += [f"{name} {', '.join(estimates)}"] if estimates else []
    if not measures:
        return None
    as_of = max(day(r, "as_of") for r in rows)
    return f"- Consensus (Yahoo, {as_of}; not in the score): {'; '.join(measures)}."


def _estimate(row: Fields, *, first: bool) -> str:
    """Write one measure and year: the average, its growth, the analysts and the revision."""
    measure, period = text(row, "measure"), text(row, "period")
    avg = optional_number(row, "avg")
    written = _money(avg) if measure == "revenue" else fixed(avg)
    growth = _signed_pct(optional_number(row, "growth_pct")) + (
        " on the year before" if first else ""
    )
    details = [growth, f"{fixed(optional_number(row, 'analysts'), 0)} analysts"]
    if period == REVISED_YEAR:
        revision = optional_number(row, "revision_pct")
        details.append(
            f"revised {_signed_pct(revision)} since {optional_day(row, 'revision_since')}"
            if revision is not None
            else "no revision yet"
        )
    year = dict(YEARS)[period]
    return f"{year} {written}{_ccy(row)} ({', '.join(details)})"


def surprise_line(row: Fields | None) -> str | None:
    """Write the latest quarter's EPS against the consensus before it; None without one."""
    if row is None:
        return None
    reported = optional_day(row, "results_date")
    when = f"reported {reported}" if reported else "results day not in the calendar"
    return (
        f"- Last surprise (Yahoo; not in the score): the quarter to {day(row, 'period_end')}, "
        f"{when}: EPS {fixed(optional_number(row, 'eps_actual'))} against "
        f"{fixed(optional_number(row, 'eps_estimate'))} expected "
        f"({_signed_pct(optional_number(row, 'surprise_pct'))})."
    )


def short_line(row: Fields | None) -> str | None:
    """Write the newest settlement's short interest and its change; None without one."""
    if row is None:
        return None
    days = optional_number(row, "days_to_cover")
    cover = "days to cover n/a" if days is None else f"{fixed(days, 1)} days to cover"
    prior = optional_day(row, "prior_settlement")
    change = (
        f"shares sold short {_signed_pct(optional_number(row, 'change_pct'))} since {prior}"
        if prior
        else "no earlier settlement stored"
    )
    return (
        f"- Short interest (Yahoo, settled {day(row, 'settlement')}; not in the score): "
        f"{_pct(optional_number(row, 'pct_float'))} of the float, {cover}; {change}."
    )


def trials_block(sponsor: str | None, rows: Sequence[Fields], after: date) -> list[str]:
    """List the running trials and those the registry changed after `after`; [] without any."""
    if not rows:
        return []
    running = [r for r in rows if text(r, "status") in RUNNING]
    shown = sorted(
        (r for r in rows if text(r, "status") in RUNNING or day(r, "last_update") > after),
        key=_completion_order,
    )
    lead = f", lead sponsor {sponsor}" if sponsor else ""
    return [
        f"## Trials (ClinicalTrials.gov{lead}: {len(rows)} stored, {len(running)} running)",
        "",
        *([_trial(r) for r in shown] or [f"- no running trials and no changes since {after}"]),
    ]


def _completion_order(row: Fields) -> tuple[bool, date, str]:
    """Sort by the soonest primary completion first, trials without one last."""
    completion = optional_day(row, "primary_completion")
    return (completion is None, completion or date.max, text(row, "nct_id"))


def _trial(row: Fields) -> str:
    phase = optional_text(row, "phase")
    status = text(row, "status").replace("_", " ").lower()
    head = ", ".join(part for part in (text(row, "nct_id"), phase, status) if part)
    posted = optional_day(row, "results_posted")
    facts = [
        _completion(row),
        *([f"results posted {_long_date(posted)}"] if posted else []),
        f"registry updated {_long_date(day(row, 'last_update'))}",
    ]
    return f"- {head}: {text(row, 'title')}. {'; '.join(facts)}. ({text(row, 'url')})"


def _completion(row: Fields) -> str:
    completion = optional_day(row, "primary_completion")
    if completion is None:
        return "Primary completion not given"
    basis = "actual" if row["primary_completion_actual"] is True else "estimate"
    prior = optional_day(row, "prior_primary_completion")
    moved = f", moved from {_long_date(prior)}" if prior and prior != completion else ""
    return f"Primary completion {_long_date(completion)} ({basis}){moved}"


def series_block(rows: Sequence[Fields]) -> list[str]:
    """List the sector series of the company's industry, last close first; [] without any."""
    if not rows:
        return []
    industries = ", ".join(sorted({text(r, "industry") for r in rows}))
    return [f"## Sector series (industry {industries})", "", *(_series(r) for r in rows)]


def _series(row: Fields) -> str:
    name, symbol = text(row, "name"), text(row, "symbol")
    label = name if f"({symbol}" in name else f"{name} ({symbol})"  # a proxy names its symbol
    close = optional_number(row, "close")
    if close is None:
        return f"- {label}: no closes stored yet."
    changes = ", ".join(
        f"{span} {_signed_pct(optional_number(row, key))}" for span, key in SERIES_CHANGES
    )
    return f"- {label}: {fixed(close)}{_ccy(row)} on {day(row, 'date')}; {changes}."


# ---------------------------------------------------------------- figures as text
def fixed(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:,.1f}%"


def _signed_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+,.1f}%"


def _money(value: float | None) -> str:
    """Write revenue in billions from a billion on, else in millions."""
    if value is None:
        return "n/a"
    if abs(value) >= BILLION:
        return f"{value / BILLION:,.2f}bn"
    return f"{value / MILLION:,.1f}m"


def _ccy(row: Fields) -> str:
    ccy = optional_text(row, "ccy")
    return f" {ccy}" if ccy else ""


def _long_date(when: date) -> str:
    return f"{when.day} {when:%b %Y}"
