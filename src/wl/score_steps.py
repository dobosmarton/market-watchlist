"""What each step of a refresh did to every score: the cause behind a verdict that moves.

A refresh runs its jobs one after another and rebuilds the marts last. The marts are views,
and the store keeps the old ones until the rebuild, so the scores can be read after each job,
on the old rules, and once more after the rebuild, on the new ones. The difference between two
readings is what the step between them did; no scoring formula is written twice, and a run's
steps add up to its whole move. ``marts.verdict_changes`` takes a crossing's cause from them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Self, cast

import duckdb

from wl.log import get_logger
from wl.models import ScoreStep, StepCause

if TYPE_CHECKING:
    from collections.abc import Mapping

    from wl.store import Row, Store

log = get_logger(__name__)

BETWEEN_RUNS = "between runs"  # what changed since the last score on file, outside any step
REBUILD = "rebuild"
SAME_SCORE = 1e-6  # two readings of the same data differ by the order DuckDB adds in (1e-13)

# compared_with: what marts.peer_valuation sets the company's multiple against
_READING = """
SELECT
    s.slug, s.score, s.verdict, s.gate, s.buy_from, t.period_end, t.fiscal_year_end,
    p.value AS multiple,
    CASE p.basis WHEN 'peers' THEN p.peer_median WHEN 'broad' THEN p.benchmark END
        AS compared_with
FROM marts.scores AS s
LEFT JOIN marts.fin_ttm AS t USING (slug)
LEFT JOIN marts.peer_valuation AS p USING (slug)
"""

# each company's score as last left on file: by a refresh's log or by a later step
_ON_FILE = """
SELECT slug, score, verdict, gate, buy_from
FROM (
    SELECT slug, score, verdict, gate, buy_from, logged_at, 0 AS seq FROM score_log
    UNION ALL
    SELECT slug, score_after, verdict_after, gate_after, buy_from_after, logged_at, seq
    FROM score_steps
)
QUALIFY row_number() OVER (PARTITION BY slug ORDER BY logged_at DESC, seq DESC) = 1
"""


@dataclass(frozen=True, slots=True)
class Reading:
    """One company's score at one moment, with what tells a step's causes apart."""

    score: float
    verdict: str | None
    gate: str | None
    buy_from: float
    period_end: date | None = None  # the newest period its trailing figures reach
    fiscal_year_end: date | None = None
    multiple: float | None = None  # its own, against its peers' or its industry's average
    compared_with: float | None = None


@dataclass(frozen=True, slots=True)
class Change:
    """What a step did to one company's score: its reading before the step and after."""

    slug: str
    before: Reading
    after: Reading


class StepLog:
    """Logs what each step of one run did, from a reading before it and one after.

    A reading that fails (the old marts may not read a changed raw table) never stops the
    run: the next good one covers the steps since the last, and their cause is untraced.
    """

    def __init__(self, last: Mapping[str, Reading]) -> None:
        self._run_at = datetime.now(UTC).replace(tzinfo=None)
        self._last = last
        self._seq = 0
        self._missed_a_reading = False

    @classmethod
    def start(cls, store: Store) -> Self:
        """Begin a run's log with what changed since the last score on file."""
        steps = cls(_readings(store.query(_ON_FILE)))
        steps.record(store, BETWEEN_RUNS, "untraced")
        return steps

    def record(self, store: Store, step: str, cause: StepCause) -> None:
        """Log each score the step moved, now that it is done."""
        try:
            now = read_scores(store)
        except duckdb.Error as exc:
            log.warning("score_steps.unread", step=step, error=str(exc))
            self._missed_a_reading = True
            return

        store.log_steps(
            [self._entry(step, cause, change) for change in changes_between(self._last, now)]
        )
        self._last = now
        self._seq += 1
        self._missed_a_reading = False

    def _entry(self, step: str, cause: StepCause, change: Change) -> ScoreStep:
        before, after = change.before, change.after
        return ScoreStep(
            run_at=self._run_at, seq=self._seq, slug=change.slug, step=step,
            cause="untraced" if self._missed_a_reading else whose_change(cause, change),
            score_before=before.score, score_after=after.score,
            verdict_before=before.verdict, verdict_after=after.verdict,
            gate_before=before.gate, gate_after=after.gate,
            buy_from_before=before.buy_from, buy_from_after=after.buy_from,
        )  # fmt: skip


def read_scores(store: Store) -> dict[str, Reading]:
    """Read every score as the marts give it now; none before the marts are first built."""
    return _readings(store.query(_READING)) if store.has_mart("scores") else {}


def changes_between(before: Mapping[str, Reading], after: Mapping[str, Reading]) -> list[Change]:
    """List the scores that moved, of the companies both readings have, by slug."""
    both = (
        Change(slug, before[slug], after[slug]) for slug in sorted(before.keys() & after.keys())
    )
    return [change for change in both if _moved(change)]


def whose_change(step_cause: StepCause, change: Change) -> StepCause:
    """Say whose change a step's was, where the step alone does not tell.

    Figures that reach a newer period are the company's results; any others correct or add to
    past ones. The peers job also loads each company's own market cap and trailing figures, so
    its change is the company's price when its own multiple moved at least as far as what it is
    compared with.
    """
    if step_cause == "figures" and _reaches_a_newer_period(change):
        return "company"
    if step_cause == "peers" and _moved_by_its_own_multiple(change):
        return "price"
    return step_cause


def _moved(change: Change) -> bool:
    before, after = change.before, change.after
    return abs(after.score - before.score) > SAME_SCORE or (
        (before.verdict, before.gate, before.buy_from)
        != (after.verdict, after.gate, after.buy_from)
    )


def _reaches_a_newer_period(change: Change) -> bool:
    before, after = change.before, change.after
    return _is_newer(after.period_end, than=before.period_end) or _is_newer(
        after.fiscal_year_end, than=before.fiscal_year_end
    )


def _is_newer(day: date | None, *, than: date | None) -> bool:
    return day is not None and (than is None or day > than)


def _moved_by_its_own_multiple(change: Change) -> bool:
    before, after = change.before, change.after
    own = _relative_move(before.multiple, after.multiple)
    others = _relative_move(before.compared_with, after.compared_with)
    return own > 0 and own >= others


def _relative_move(before: float | None, after: float | None) -> float:
    """How far a multiple moved, as a share of what it was; one that came or went moved furthest."""
    if before == after:
        return 0.0
    if before is None or after is None or before == 0:
        return math.inf
    return abs(after / before - 1)


def _readings(rows: list[Row]) -> dict[str, Reading]:
    """Type the rows of either query; a score on file has neither periods nor multiples."""
    return {
        str(row["slug"]): Reading(
            score=_number(row["score"]),
            verdict=cast("str | None", row["verdict"]),
            gate=cast("str | None", row["gate"]),
            buy_from=_number(row["buy_from"]),
            period_end=cast("date | None", row.get("period_end")),
            fiscal_year_end=cast("date | None", row.get("fiscal_year_end")),
            multiple=cast("float | None", row.get("multiple")),
            compared_with=cast("float | None", row.get("compared_with")),
        )
        for row in rows
    }


def _number(value: object) -> float:
    """Read a figure as a float: the marts' thresholds are DECIMAL."""
    return float(str(value))
