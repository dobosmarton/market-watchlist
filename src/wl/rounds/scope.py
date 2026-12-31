"""Decide which companies a research round reviews in full, from the store alone.

The scope, kept in the round's scope.json, gives per company its tier (`full` or `skip`), the
triggers that make it `full` with their evidence, its previous review (the latest in
raw_reviews before the round date), `since` and `base_close` (the last close before that
review, which its data brief compares with) and the snapshot close (the last close before the
round date). ``scope_brief`` turns it into the "Where to spend the time" section of the
agents' brief.

A company is `full` when any trigger holds, over the window from its previous review's date to
the round date:
- held: we hold shares of it (marts.positions);
- reported: it reported after its last review (a standing research/review_due signal);
- results: a quarter's EPS beat or missed the consensus by the mart's limit, dated in the
  window (estimates/results_beat, results_miss);
- check_due: a check that was open when the round began is due by the round date, on its own day
  or with the results it waits for (marts.check_dates);
- event: a confirmed event from our research notes is dated in the window;
- trial: the trial registry changed a trial's status or primary completion, or posted its
  results, in the window (trial/trial_status, trial_date_moved, trial_results_posted);
- filing: a filing or exchange announcement in the window, of a kind that is not routine;
- insiders: a cluster of insider buys, or an insider's sale above the mart's limit;
- consensus: this fiscal year's consensus was cut or raised over the last month (a standing
  estimates/estimates_cut or estimates_raised signal, which lapses about a month on);
- shorts: the shares sold short jumped between two settlements in the window
  (price/short_interest_jump; a standing short_interest_high is no trigger, as it would hold
  every round while the short interest stays high);
- move: the close moved at least max(5%, 2 sigma) since the base close, sigma being the spread
  of the company's returns over as many trading days, in its last 250 closes;
- series: a sector series of the company's industry moved past the mart's monthly limit, its
  last close in the window (industry/series_move);
- verdict: a verdict crossing waits for its bear-case review (score/challenge_due);
- stale: the previous review is more than 45 days old, or there is none.
Consensus, surprises and short interest are Yahoo's and never reach the score; they only
choose where the round looks.
A check judged on or after the round date counts as open, so the scope of a past round can be
worked out again from today's store; `reported` cannot (the review_due signal compares with
the store's latest review).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter

from wl.models import RESEARCH
from wl.rounds.closes import Move, base_close, closes_before, price_move, snapshot_close
from wl.rounds.values import by_slug, day, optional_day, text

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from wl.rounds.closes import Close
    from wl.store import Store

MAX_DAYS_BETWEEN_REVIEWS = 45
UPCOMING_DAYS = 7  # dated items listed (not triggers) for the week after the round

type Tier = Literal["full", "skip"]
FULL: Tier = "full"
SKIP: Tier = "skip"

type TriggerName = Literal[
    "held", "reported", "results", "check_due", "event", "trial", "filing", "insiders",
    "consensus", "shorts", "move", "series", "verdict", "stale",
]  # fmt: skip
TRIGGERS: tuple[TriggerName, ...] = (
    "held", "reported", "results", "check_due", "event", "trial", "filing", "insiders",
    "consensus", "shorts", "move", "series", "verdict", "stale",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class SignalRule:
    """Which rows of marts.signals fire a trigger."""

    category: str
    kinds: frozenset[str] = frozenset()  # every kind of the category when empty
    routine: frozenset[str] = frozenset()  # kinds that alone do not need a review
    in_window: bool = True  # False for a condition that stands, whatever its date

    def fits(self, signal: Signal, window: Window) -> bool:
        return (
            signal.category == self.category
            and (not self.kinds or signal.kind in self.kinds)
            and signal.kind not in self.routine
            and (not self.in_window or window.holds(signal.date))
        )


SIGNAL_RULES: dict[TriggerName, SignalRule] = {
    "reported": SignalRule("research", frozenset({"review_due"}), in_window=False),
    "results": SignalRule("estimates", frozenset({"results_beat", "results_miss"})),
    "trial": SignalRule("trial"),
    # a 5% holder's notice: SEC 13D/13G, an exchange's major-shareholding notice
    "filing": SignalRule("filing", routine=frozenset({"major_holder"})),
    "insiders": SignalRule("insider", frozenset({"insider_cluster", "insider_sale"})),
    "consensus": SignalRule(
        "estimates", frozenset({"estimates_cut", "estimates_raised"}), in_window=False
    ),
    "shorts": SignalRule("price", frozenset({"short_interest_jump"})),
    "series": SignalRule("industry", frozenset({"series_move"})),
    "verdict": SignalRule("score", frozenset({"challenge_due"}), in_window=False),
}


@dataclass(frozen=True, slots=True)
class Signal:
    date: date
    category: str
    kind: str
    title: str


@dataclass(frozen=True, slots=True)
class Check:
    id: str
    question: str
    due: date | None
    status: str
    judged: date | None


@dataclass(frozen=True, slots=True)
class Event:
    """A dated event of our research notes."""

    date: date
    title: str
    confirmed: bool


@dataclass(frozen=True, slots=True)
class Position:
    opened: date | None


@dataclass(frozen=True, slots=True)
class Window:
    start: date
    end: date

    def holds(self, day: date) -> bool:
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True)
class Item:
    """One dated piece of evidence: a signal, an event or a check."""

    date: dt.date  # pydantic would take a bare `date` for this field itself
    title: str


@dataclass(frozen=True, slots=True)
class Trigger:
    name: TriggerName
    items: tuple[Item, ...] = ()
    check_ids: tuple[str, ...] = ()
    move: Move | None = None


@dataclass(frozen=True, slots=True)
class Facts:
    """What the store holds on one company, as the triggers read it."""

    previous_review: date | None = None
    position: Position | None = None
    signals: tuple[Signal, ...] = ()
    checks: tuple[Check, ...] = ()
    events: tuple[Event, ...] = ()
    closes: tuple[Close, ...] = ()


@dataclass(frozen=True, slots=True)
class CompanyScope:
    slug: str
    name: str
    tier: Tier
    triggers: tuple[Trigger, ...]
    previous_review: date | None
    since: date | None
    base_close: float | None
    snapshot: date | None
    snapshot_close: float | None
    move: Move | None  # measured whether or not it is a trigger
    upcoming: tuple[Item, ...]


@dataclass(frozen=True, slots=True)
class Scope:
    round_date: date
    companies: tuple[CompanyScope, ...]

    def in_full(self) -> Scope:
        """Return the scope of only the companies the round reviews in full."""
        return replace(self, companies=tuple(c for c in self.companies if c.tier == FULL))


SCOPE_JSON = TypeAdapter(Scope)


# ---------------------------------------------------------------- triggers
def signal_trigger(name: TriggerName, signals: Sequence[Signal], window: Window) -> Trigger | None:
    """Fire the trigger when a signal fits its rule in SIGNAL_RULES."""
    rule = SIGNAL_RULES[name]
    found = tuple(Item(s.date, s.title) for s in signals if rule.fits(s, window))
    return Trigger(name, items=found) if found else None


def held(position: Position | None) -> Trigger | None:
    if position is None:
        return None
    opened = (Item(position.opened, "position opened"),) if position.opened else ()
    return Trigger("held", items=opened)


def check_due(checks: Sequence[Check], round_date: date) -> Trigger | None:
    due = [(c.due, c) for c in checks if c.due and c.due <= round_date and _open_at(c, round_date)]
    if not due:
        return None
    return Trigger(
        "check_due",
        items=tuple(Item(when, check.question) for when, check in due),
        check_ids=tuple(check.id for _, check in due),
    )


def event(events: Sequence[Event], window: Window) -> Trigger | None:
    found = tuple(Item(e.date, e.title) for e in events if e.confirmed and window.holds(e.date))
    return Trigger("event", items=found) if found else None


def moved(move: Move | None) -> Trigger | None:
    if move is None or abs(move.pct) < move.bar_pct:
        return None
    return Trigger("move", move=move)


def stale(previous_review: date | None, round_date: date) -> Trigger | None:
    if previous_review is None:
        return Trigger("stale")
    days = (round_date - previous_review).days
    if days <= MAX_DAYS_BETWEEN_REVIEWS:
        return None
    return Trigger("stale", items=(Item(previous_review, f"last review {days} days ago"),))


def _open_at(check: Check, round_date: date) -> bool:
    """Tell whether a check was open when the round began (judged in it or not at all)."""
    return check.status == "open" or (check.judged is not None and check.judged >= round_date)


# ---------------------------------------------------------------- one company


def assess(slug: str, name: str, facts: Facts, round_date: date) -> CompanyScope:
    previous = facts.previous_review
    start = previous or round_date - timedelta(days=MAX_DAYS_BETWEEN_REVIEWS)
    window = Window(start=start, end=round_date)
    base = base_close(facts.closes, previous, round_date)
    snapshot = snapshot_close(facts.closes, round_date)
    # a first review has no earlier update to compare a move with
    move = price_move(facts.closes, base, snapshot) if previous and base and snapshot else None
    found = (
        held(facts.position),
        check_due(facts.checks, round_date),
        event(facts.events, window),
        moved(move),
        stale(previous, round_date),
        *(signal_trigger(name, facts.signals, window) for name in SIGNAL_RULES),
    )
    triggers = tuple(sorted((t for t in found if t), key=lambda t: TRIGGERS.index(t.name)))
    return CompanyScope(
        slug=slug,
        name=name,
        tier=FULL if triggers else SKIP,
        triggers=triggers,
        previous_review=previous,
        since=base.date if base else None,
        base_close=base.close if base else None,
        snapshot=snapshot.date if snapshot else None,
        snapshot_close=snapshot.close if snapshot else None,
        move=move,
        upcoming=upcoming(facts, round_date),
    )


def upcoming(facts: Facts, round_date: date) -> tuple[Item, ...]:
    """List the confirmed events and the checks due in the week after the round."""
    ahead = Window(
        start=round_date + timedelta(days=1), end=round_date + timedelta(days=UPCOMING_DAYS)
    )
    events = [Item(e.date, e.title) for e in facts.events if e.confirmed and ahead.holds(e.date)]
    checks = _checks_in(ahead, facts.checks, round_date)
    return tuple(sorted([*events, *checks], key=lambda i: i.date))


def _checks_in(window: Window, checks: Sequence[Check], round_date: date) -> list[Item]:
    """Return one item for each day with checks due: a report can answer many."""
    due = [
        (c.due, c.id) for c in checks if c.due and window.holds(c.due) and _open_at(c, round_date)
    ]
    days = sorted({when for when, _ in due})
    return [Item(d, _due_title([check_id for when, check_id in due if when == d])) for d in days]


def _due_title(ids: Sequence[str]) -> str:
    return f"check `{ids[0]}` due" if len(ids) == 1 else f"{len(ids)} checks due"


# ---------------------------------------------------------------- the store
def scope_of(store: Store, round_date: date) -> Scope:
    """Work out the round's scope: every company of the watchlist, `full` first."""
    signals, checks, events = _signals(store), _checks(store), _events(store)
    closes = closes_before(store, round_date)
    reviews = {
        text(r, "slug"): day(r, "date")
        for r in store.query(
            "SELECT slug, max(date) AS date FROM raw_reviews WHERE date < ? GROUP BY slug",
            [round_date],
        )
    }
    positions = {
        text(r, "slug"): Position(optional_day(r, "opened"))
        for r in store.query("SELECT slug, opened FROM positions")
    }
    names = {
        text(r, "slug"): text(r, "name") for r in store.query("SELECT slug, name FROM companies")
    }
    companies = [
        assess(
            slug,
            name,
            Facts(
                previous_review=reviews.get(slug),
                position=positions.get(slug),
                signals=signals.get(slug, ()),
                checks=checks.get(slug, ()),
                events=events.get(slug, ()),
                closes=closes.get(slug, ()),
            ),
            round_date,
        )
        for slug, name in names.items()
    ]
    listed = sorted(companies, key=lambda c: (c.tier != FULL, c.slug))
    return Scope(round_date=round_date, companies=tuple(listed))


def _signals(store: Store) -> dict[str, tuple[Signal, ...]]:
    rows = store.query(
        "SELECT slug, date, category, kind, title FROM signals "
        "WHERE date IS NOT NULL AND list_contains(?, category) ORDER BY slug, date, kind, title",
        [sorted({rule.category for rule in SIGNAL_RULES.values()})],
    )
    return {
        slug: tuple(
            Signal(day(r, "date"), text(r, "category"), text(r, "kind"), text(r, "title"))
            for r in group
        )
        for slug, group in by_slug(rows).items()
    }


def _checks(store: Store) -> dict[str, tuple[Check, ...]]:
    rows = store.query(
        "SELECT slug, id, question, date AS due, status, judged FROM check_dates "
        "ORDER BY slug, due, id"
    )
    return {
        slug: tuple(
            Check(
                id=text(r, "id"),
                question=text(r, "question"),
                due=optional_day(r, "due"),
                status=text(r, "status"),
                judged=optional_day(r, "judged"),
            )
            for r in group
        )
        for slug, group in by_slug(rows).items()
    }


def _events(store: Store) -> dict[str, tuple[Event, ...]]:
    rows = store.query(
        "SELECT slug, date, title, confirmed FROM raw_calendar WHERE source = ? "
        "ORDER BY slug, date, kind",
        [RESEARCH],
    )
    return {
        slug: tuple(
            Event(day(r, "date"), text(r, "title"), confirmed=r["confirmed"] is True) for r in group
        )
        for slug, group in by_slug(rows).items()
    }


# ---------------------------------------------------------------- scope.json


def write_scope(scope: Scope, path: Path) -> None:
    path.write_bytes(SCOPE_JSON.dump_json(scope, indent=2) + b"\n")


def load_scope(path: Path) -> Scope:
    return SCOPE_JSON.validate_json(path.read_bytes())
