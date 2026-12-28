"""A company's daily closes: the two a round compares, and the move between them.

A round's snapshot is the last close before its date. Its base is the close the company's previous
review used. How far the price moved between the two is measured against the company's own range:
the spread of its returns over as many trading days, in its last ``SIGMA_CLOSES`` closes.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

from wl.rounds.values import by_slug, day, number

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from wl.store import Store

MIN_MOVE_PCT = 5.0
MOVE_SIGMAS = 2.0
SIGMA_CLOSES = 250
FIRST_REVIEW_DAYS = 91  # a company never reviewed: its brief covers about three months


@dataclass(frozen=True, slots=True)
class Close:
    date: date
    close: float


@dataclass(frozen=True, slots=True)
class Move:
    pct: float
    sigma_pct: float | None
    bar_pct: float
    days: int
    base_date: date
    base_close: float
    snapshot_date: date
    snapshot_close: float


def closes_before(store: Store, end: date) -> dict[str, tuple[Close, ...]]:
    """Return each company's daily closes before a day, oldest first."""
    rows = store.query(
        "SELECT slug, date, close FROM raw_prices WHERE date < ? AND close IS NOT NULL "
        "ORDER BY slug, date",
        [end],
    )
    return {
        slug: tuple(Close(day(r, "date"), number(r, "close")) for r in group)
        for slug, group in by_slug(rows).items()
    }


def base_close(
    closes: Sequence[Close], previous_review: date | None, round_date: date
) -> Close | None:
    """Return the close the previous review used: the last one before its date.

    A company never reviewed gets the close about three months back, as a first review covers.
    """
    if previous_review is None:
        start = round_date - timedelta(days=FIRST_REVIEW_DAYS)
        return _last(c for c in closes if c.date <= start)
    return _last(c for c in closes if c.date < previous_review)


def snapshot_close(closes: Sequence[Close], round_date: date) -> Close | None:
    return _last(c for c in closes if c.date < round_date)


def price_move(closes: Sequence[Close], base: Close, snapshot: Close) -> Move | None:
    """Measure the move from base to snapshot against the company's own range.

    The bar is MIN_MOVE_PCT or MOVE_SIGMAS standard deviations of the returns over windows of
    as many trading days in the last SIGMA_CLOSES closes, whichever is larger.
    """
    days = sum(1 for c in closes if base.date < c.date <= snapshot.date)
    if not days:
        return None
    recent = [c.close for c in closes if c.date <= snapshot.date][-SIGMA_CLOSES:]
    sigma = return_sigma(recent, days)
    bar = MIN_MOVE_PCT if sigma is None else max(MIN_MOVE_PCT, MOVE_SIGMAS * sigma)
    return Move(
        pct=(snapshot.close / base.close - 1) * 100,
        sigma_pct=sigma,
        bar_pct=bar,
        days=days,
        base_date=base.date,
        base_close=base.close,
        snapshot_date=snapshot.date,
        snapshot_close=snapshot.close,
    )


def return_sigma(closes: Sequence[float], days: int) -> float | None:
    """Return the standard deviation, in %, of the returns over every run of `days` closes."""
    returns = [(closes[i + days] / closes[i] - 1) * 100 for i in range(len(closes) - days)]
    return statistics.stdev(returns) if len(returns) > 1 else None


def _last(closes: Iterable[Close]) -> Close | None:
    return max(closes, key=lambda c: c.date, default=None)
