"""Carry out the watchlist's selection: which companies join it and which leave.

``marts.selection`` decides from the store alone; this module reads its plan, applies it
through ``wl.live`` (each change is the same edit the owner would make) and says what it did.
A company joins before the one it displaces leaves, so a place is given up only once the new
company is in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from wl import live
from wl.config import load_watchlist
from wl.models import ListChangeKind  # noqa: TC001  # pydantic reads Move's types
from wl.sources.base import ProviderError
from wl.sources.candidates import load_entry
from wl.store import Store
from wl.watchlist_file import WatchlistEditError

if TYPE_CHECKING:
    from datetime import date

    from wl.settings import Settings

DISPLACED = "displaced"


@dataclass(frozen=True, slots=True)
class Move:
    """One company that would join or leave, and why it waits if it does."""

    change: ListChangeKind
    key: str  # the slug it has, or would get
    name: str
    rule: str
    reason: str
    replaces: str | None  # the company a new one displaces
    held_back: str | None
    buyable: bool = True  # the owner's broker offers it

    def line(self) -> str:
        verb = "join" if self.change == "added" else "leave"
        waits = f" (waits: {self.held_back})" if self.held_back else ""
        followed = "" if self.buyable else " (your broker does not offer it yet)"
        return f"{verb:5} {self.key} [{self.rule}] {self.name}{followed}: {self.reason}{waits}"


_MOVES = TypeAdapter(tuple[Move, ...])


@dataclass(frozen=True, slots=True)
class Plan:
    enabled: bool
    moves: tuple[Move, ...]

    @property
    def due(self) -> tuple[Move, ...]:
        return tuple(move for move in self.moves if move.held_back is None)

    def lines(self) -> list[str]:
        return [move.line() for move in self.moves] or ["nothing would join or leave"]


@dataclass(frozen=True, slots=True)
class Result:
    """What came of one move: carried out, or the problem that stopped it."""

    move: Move
    problem: str | None = None

    def line(self) -> str:
        if self.problem is None:
            return self.move.line()
        return f"failed: {self.move.key}: {self.problem}"


@dataclass(frozen=True, slots=True)
class Outcome:
    """What applying a plan did, move by move."""

    results: tuple[Result, ...]

    @property
    def failed(self) -> tuple[Result, ...]:
        return tuple(result for result in self.results if result.problem is not None)

    def lines(self) -> list[str]:
        done = [result for result in self.results if result.problem is None]
        return [result.line() for result in (*done, *self.failed)]


def plan_of(settings: Settings) -> Plan:
    with Store.open(settings, read_only=True) as store:
        return read_plan(store)


def read_plan(store: Store) -> Plan:
    rows = store.query("SELECT * EXCLUDE (seq) FROM marts.selection ORDER BY seq, change, key")
    stated = store.query("SELECT enabled FROM raw_selection")
    return Plan(
        enabled=bool(stated and stated[0]["enabled"]),
        moves=_MOVES.validate_python(rows),
    )


def apply_plan(settings: Settings, plan: Plan, today: date) -> Outcome:
    """Carry out the plan's due moves: the new companies first, then those that leave.

    A displaced company keeps its place when the one that was to replace it could not join.
    """
    joined = [_carry_out(settings, move, today) for move in plan.due if move.change == "added"]
    keeping = {result.move.replaces for result in joined if result.problem is not None}
    leaving = [
        move
        for move in plan.due
        if move.change == "retired" and (move.rule != DISPLACED or move.key not in keeping)
    ]
    left = [_carry_out(settings, move, today) for move in leaving]
    return Outcome(results=(*joined, *left))


def _carry_out(settings: Settings, move: Move, today: date) -> Result:
    try:
        if move.change == "retired":
            live.retire_company(settings, move.key, live.Why(move.rule, move.reason, today))
        else:
            _join(settings, move, today)
    except (live.ChangeRefusedError, WatchlistEditError, ProviderError) as exc:
        return Result(move, problem=str(exc))
    return Result(move)


def _join(settings: Settings, move: Move, today: date) -> None:
    """Add a new company, or bring back one that retired earlier."""
    why = live.Why(move.rule, move.reason, today)
    retired = {company.slug for company in load_watchlist(settings.watchlist_path).retired}
    if move.key in retired:
        live.reinstate_company(settings, move.key, why)
        live.set_buyable(settings, move.key, buyable=move.buyable, today=today)
    else:
        live.add_company(settings, load_entry(settings.candidates_dir, move.key), why=why)
