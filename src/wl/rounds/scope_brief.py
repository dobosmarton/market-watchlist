"""Say what a round's scope means for people: its table, and the agents' brief on it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from wl.rounds.closes import MIN_MOVE_PCT, MOVE_SIGMAS
from wl.rounds.scope import FULL, TRIGGERS, UPCOMING_DAYS

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import date

    from wl.rounds.closes import Move
    from wl.rounds.scope import CompanyScope, Item, Scope, Trigger, TriggerName

MINUS = "\N{MINUS SIGN}"
MAX_ITEMS_SHOWN = 3  # evidence items per trigger
# the brief's groups, in order: a company goes to the first its triggers fit
type Group = Literal["holdings", "dated", "moves", "rest"]
GROUPS: dict[Group, str] = {
    "holdings": "**Holdings first.** A company whose data brief has a `HELD` line gets a full "
    "news search and every open check looked at, whatever its price did.",
    "dated": "**Reported and dated items.** Review a new period, a result or a dated event in "
    "full against the open checks, and judge the checks that fell due.",
    "moves": "**Moves** beyond the company's own range, largest first: find the cause or say "
    "none was found. Compare with the sector or index where the brief or a source allows.",
    "rest": "**The rest.** A filing, an insider trade, a revised consensus, a jump in short "
    "interest, a sector series move, a score signal or a long gap since the previous review: "
    "read it and say what it changes.",
}
DATED_TRIGGERS: frozenset[TriggerName] = frozenset(
    {"reported", "results", "check_due", "event", "trial"}
)


def table(scope: Scope) -> str:
    lines = [
        f"{c.tier:4}  {c.slug:9} {', '.join(t.name for t in c.triggers) or '-':34} {c.name}"
        for c in scope.companies
    ]
    full = scope.in_full().companies
    counts = " · ".join(
        f"{name} {sum(1 for c in full if any(t.name == name for t in c.triggers))}"
        for name in TRIGGERS
    )
    return "\n".join([*lines, f"full {len(full)} of {len(scope.companies)} · {counts}"])


def brief(scope: Scope) -> str:
    """Write the round brief's "Where to spend the time" section, from the scope alone."""
    full = scope.in_full().companies
    skipped = sorted((c for c in scope.companies if c.tier != FULL), key=lambda c: c.name)
    lines = [
        "## Where to spend the time",
        "",
        (
            f"This round reviews {len(full)} of the {len(scope.companies)} companies in full: "
            "each has a trigger since its own previous review, listed after its name. The "
            "others get no new section, no review and no Notion push."
        ),
    ]
    for group, instruction in GROUPS.items():
        if members := [c for c in full if _group(c) == group]:
            lines += ["", f"- {instruction}"]
            lines += [f"  - {_line(c)}" for c in _in_order(group, members)]
    lines += _snapshot_note(
        full, max((c.snapshot for c in scope.companies if c.snapshot), default=None)
    )
    lines += ["", "Coordinator only, not part of the agents' brief:", ""]
    lines += _untouched(skipped)
    return "\n".join(lines) + "\n"


def _untouched(skipped: Sequence[CompanyScope]) -> list[str]:
    """Name the untouched companies, and what the store has on them a person may weigh."""
    lines = [f"- Untouched this round: {', '.join(c.name for c in skipped) or 'none'}."]
    # a move as the reader sees it: -4.98% reads as 5.0%
    quiet = sorted(
        ((c.name, c.move) for c in skipped if c.move and round(abs(c.move.pct), 1) >= MIN_MOVE_PCT),
        key=lambda pair: -abs(pair[1].pct),
    )
    if quiet:
        moves = ", ".join(f"{name} {_pct(m.pct)} (bar {m.bar_pct:.1f}%)" for name, m in quiet)
        lines.append(
            f"- Moves of {MIN_MOVE_PCT:.0f}% or more inside the company's own range (below its "
            f"bar of {MOVE_SIGMAS:.0f} sigma), so untouched: {moves}."
        )
    ahead = "; ".join(f"{c.name}: {_dated(c.upcoming)}" for c in skipped if c.upcoming)
    if ahead:
        lines.append(
            f"- Dated in the {UPCOMING_DAYS} days after the round, at untouched companies: {ahead}."
        )
    return lines


def _in_order(group: Group, members: Sequence[CompanyScope]) -> list[CompanyScope]:
    """Sort a group by name, and the moves by their size."""
    if group == "moves":
        return sorted(members, key=lambda c: -abs(_trigger_move(c)))
    return sorted(members, key=lambda c: c.name)


def _group(company: CompanyScope) -> Group:
    names = {t.name for t in company.triggers}
    if "held" in names:
        return "holdings"
    if names & DATED_TRIGGERS:
        return "dated"
    if "move" in names:
        return "moves"
    return "rest"


def _trigger_move(company: CompanyScope) -> float:
    return next((t.move.pct for t in company.triggers if t.move), 0.0)


def _line(company: CompanyScope) -> str:
    parts = [_described(t) for t in company.triggers]
    names = {t.name for t in company.triggers}
    if "move" not in names and company.move:
        parts.append(f"price {_since(company.move)}")
    if company.upcoming:
        parts.append(f"coming: {_dated(company.upcoming)}")
    return f"{company.name} (`{company.slug}`): " + " · ".join(parts) + "."


def _described(trigger: Trigger) -> str:
    match trigger.name:
        case "held":
            return f"held since {trigger.items[0].date}" if trigger.items else "held"
        case "check_due":
            due = zip(trigger.check_ids, trigger.items, strict=True)
            return "check due: " + ", ".join(f"`{id_}` ({item.date})" for id_, item in due)
        case "move" if trigger.move:
            return f"move {_since(trigger.move)}"
        case "stale":
            return f"stale: {trigger.items[0].title}" if trigger.items else "stale: no review yet"
        case _:
            return f"{trigger.name}: {_dated(trigger.items)}"


def _dated(items: Sequence[Item]) -> str:
    shown = "; ".join(f"{i.date} {i.title}" for i in items[:MAX_ITEMS_SHOWN])
    more = len(items) - MAX_ITEMS_SHOWN
    return f"{shown}; and {more} more" if more > 0 else shown


def _since(move: Move) -> str:
    sigma = (
        f", {MOVE_SIGMAS:.0f} sigma {MOVE_SIGMAS * move.sigma_pct:.1f}%"
        if move.sigma_pct is not None
        else ""
    )
    return f"{_pct(move.pct)} since the {move.base_date} close ({move.days} trading days{sigma})"


def _snapshot_note(full: Sequence[CompanyScope], latest: date | None) -> list[str]:
    """Name the companies whose snapshot is older than the round's latest close."""
    behind = [c for c in full if c.snapshot and c.snapshot != latest]
    if not behind:
        return []
    names = ", ".join(c.name for c in behind)
    days = " or ".join(sorted({str(c.snapshot) for c in behind}))
    have = "has" if len(behind) == 1 else "have"
    note = f"{names} {have} no {latest} close in the store; use the {days} close the data brief"
    return ["", f"- {note} gives and say so."]


def _pct(value: float) -> str:
    return f"{'+' if value >= 0 else MINUS}{abs(value):.1f}%"
