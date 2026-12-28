"""Check the pages a round changed, each against its backup and its research notes file.

A changed page needs its new research update directly above its own previous one (the newest in
its backup: a round's companies were last reviewed on different dates), the update's five bold
labels, no line removed but its header and key-facts lines, whole tables and plain wording. Its
newest evidence-log row must match the notes file's review of that day, and no open check may be
past due. A page identical to its backup was not reviewed in this round, and one that moved to
``retired/`` is checked by the round's selection step: neither is checked further.

First pages, of companies new to the list, have no backup; each must hold one research update.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from itertools import pairwise
from typing import TYPE_CHECKING, Literal

from wl.rounds.page_format import (
    EM_DASH,
    FILLER,
    KEY_FACTS,
    STATUS,
    UPDATE,
    UPDATE_PARTS,
)
from wl.rounds.values import Fields, mapping, mappings, yaml_fields

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from wl.models import ThesisChange
    from wl.rounds.workspace import Round, Workspace

type State = Literal["checked", "unchanged", "retired"]

MOVES_THE_VIEW: tuple[ThesisChange, ...] = ("strengthened", "weakened", "mixed")
VERDICTS: tuple[ThesisChange, ...] = (*MOVES_THE_VIEW, "unchanged")
FIRST_REVIEW: ThesisChange = "first review"
CHANGES_EVERY_ROUND = (STATUS, KEY_FACTS)  # the lines a round may replace
EMPTY_ROW = re.compile(r"\|[\s—|]*\|")  # a table row of placeholders, as in an empty peer table
JOINED_BULLET = re.compile(r"\S\.- [A-Z]")  # a bullet run into the line before it
LOG_ROW = "| 20"  # the evidence log's rows start with their date
FLAG_CHARS = 70
REMOVED_CHARS = 110
ROWS_SHOWN = 5


@dataclass(frozen=True, slots=True)
class ResearchMatch:
    """How a page's newest log row compares with the notes file's review of that day."""

    problem: str | None = None
    on_event_alone: bool = False  # the review moved the view with no judged check behind it


@dataclass(frozen=True, slots=True)
class PageCheck:
    slug: str
    state: State = "checked"
    added: int = 0
    removed: tuple[str, ...] = ()
    in_order: bool = True  # the new update stands where it should
    flags: tuple[str, ...] = ()  # added lines with an em dash, filler or a joined bullet
    broken_rows: tuple[int, ...] = ()  # line numbers of table rows of another width
    missing_labels: tuple[str, ...] = ()
    research: ResearchMatch = field(default_factory=ResearchMatch)

    @property
    def passed(self) -> bool:
        return self.in_order and not (
            self.flags
            or self.broken_rows
            or self.missing_labels
            or self.research.problem
            or any(not line.startswith(CHANGES_EVERY_ROUND) for line in self.removed)
        )

    def lines(self) -> list[str]:
        """Return the page's line, and below it the lines removed and flagged."""
        if self.state != "checked":
            return [f"{self.slug:9} {self.state}"]
        labels = f" labels_missing={list(self.missing_labels)}" if self.missing_labels else ""
        # for the owner to read; not a fail
        grounds = " grounds=event" if self.research.on_event_alone else ""
        return [
            (
                f"{self.slug:9} +{self.added:3} -{len(self.removed)} "
                f"order={'ok' if self.in_order else 'BAD'} flags={len(self.flags)} "
                f"table_rows_off={list(self.broken_rows[:ROWS_SHOWN])}{labels} "
                f"research={self.research.problem or 'ok'}{grounds}"
            ),
            *(f"    removed: {line[:REMOVED_CHARS]}" for line in self.removed),
            *(f"    flag: {line}" for line in self.flags),
        ]


def check_changed_pages(workspace: Workspace, round_: Round) -> list[PageCheck]:
    """Check every page the round's backup holds."""
    backups = sorted((round_.backup / "companies").glob("*.md"))
    return [_check_changed(workspace, round_, backup) for backup in backups]


def check_first_pages(workspace: Workspace, round_: Round) -> list[PageCheck]:
    """Check the pages without a backup: the companies that are new in this round."""
    backed_up = {path.name for path in (round_.backup / "companies").glob("*.md")}
    new = [path for path in sorted(workspace.companies.glob("*.md")) if path.name not in backed_up]
    return [_check_first(workspace, round_, page) for page in new]


def report(checks: Sequence[PageCheck]) -> list[str]:
    """Return every page's lines, then the failing pages' names."""
    failed = [check.slug for check in checks if not check.passed]
    lines = [line for check in checks for line in check.lines()]
    return [*lines, f"failed: {', '.join(failed)}"] if failed else lines


# ---------------------------------------------------------------- one page
def _check_changed(workspace: Workspace, round_: Round, backup: Path) -> PageCheck:
    slug = backup.stem
    page = workspace.page(slug)
    if not page.exists() and workspace.page(slug, retired=True).exists():
        return PageCheck(slug, "retired")
    if page.read_bytes() == backup.read_bytes():
        return PageCheck(slug, "unchanged")
    before = backup.read_text(encoding="utf-8").splitlines()
    now = page.read_text(encoding="utf-8").splitlines()
    match = research_match(workspace, slug, now)
    return _compared(slug, before, now, match, in_order=follows_previous(now, before, round_))


def _check_first(workspace: Workspace, round_: Round, page: Path) -> PageCheck:
    now = page.read_text(encoding="utf-8").splitlines()
    match = research_match(workspace, page.stem, now, first=True)
    only_update = [line for line in now if line.startswith(UPDATE)] == [_heading(round_)]
    return _compared(page.stem, [], now, match, in_order=only_update)


def _compared(
    slug: str, before: list[str], now: list[str], research: ResearchMatch, *, in_order: bool
) -> PageCheck:
    diff = list(difflib.unified_diff(before, now, lineterm="", n=0))[2:]  # without its header
    added = [line[1:] for line in diff if line.startswith("+")]
    return PageCheck(
        slug=slug,
        added=len(added),
        removed=tuple(line[1:] for line in diff if line.startswith("-")),
        in_order=in_order,
        flags=tuple(line[:FLAG_CHARS] for line in added if _flagged(line)),
        broken_rows=broken_rows(now),
        missing_labels=missing_labels(now),
        research=research,
    )


def _heading(round_: Round) -> str:
    return f"{UPDATE}{round_.day}"


def follows_previous(now: Sequence[str], before: Sequence[str], round_: Round) -> bool:
    """Tell whether the new update stands directly above the backup's newest one."""
    previous = next((line for line in before if line.startswith(UPDATE)), None)
    headings = [line for line in now if line.startswith("## ")]
    return previous is not None and (_heading(round_), previous) in pairwise(headings)


def _flagged(line: str) -> bool:
    dash = EM_DASH in line and not EMPTY_ROW.fullmatch(line.strip())
    return dash or bool(FILLER.search(line) or JOINED_BULLET.search(line))


def missing_labels(page: Sequence[str]) -> tuple[str, ...]:
    """Name the labels the newest update lacks; each must stand on a line of its own."""
    starts = [i for i, line in enumerate(page) if line.startswith(UPDATE)]
    if not starts:
        return UPDATE_PARTS
    first = starts[0]
    end = next((i for i in range(first + 1, len(page)) if page[i].startswith("## ")), len(page))
    lines = {line.strip() for line in page[first:end]}
    return tuple(label for label in UPDATE_PARTS if f"**{label}**" not in lines)


def broken_rows(page: Sequence[str]) -> tuple[int, ...]:
    """Return the line numbers of the table rows whose width is not their header's."""
    broken: list[int] = []
    width = 0  # of the table above; 0 outside one
    for number, line in enumerate(page, start=1):
        if not line.startswith("|"):
            width = 0
            continue
        cells = line.replace("\\|", "").count("|")
        width = width or cells
        if cells != width:
            broken.append(number)
    return tuple(broken)


# ---------------------------------------------------------------- the notes file
def research_match(
    workspace: Workspace, slug: str, page: Sequence[str], *, first: bool = False
) -> ResearchMatch:
    """Compare the page's newest log row with the notes file's review of that day."""
    log = [line for line in page if line.startswith(LOG_ROW)]
    if not log:
        return ResearchMatch("no evidence log")
    when, *_, effect = (cell.strip() for cell in log[-1].strip().strip("|").split(" | "))
    path = workspace.settings.research_dir / f"{slug}.yaml"
    if not path.exists():
        return ResearchMatch(f"no {path.name}")
    note = yaml_fields(path)
    review = next((r for r in mappings(note.get("reviews")) if str(r.get("date")) == when), None)
    if review is None:
        return ResearchMatch(f"no review dated {when}")
    problem = (
        _differing_change(effect, str(review.get("change")), first=first)
        or _overdue_checks(mappings(note.get("checks")), when)
    )  # fmt: skip
    return ResearchMatch(problem, on_event_alone=moved_on_event_alone(review))


def _differing_change(effect: str, change: str, *, first: bool) -> str | None:
    word = next((verdict for verdict in VERDICTS if effect.lower().startswith(verdict)), None)
    if word and word != change:
        return f"log says {word}, file says {change}"
    if first and change != FIRST_REVIEW:
        return f"the first review's change is {change}, not {FIRST_REVIEW}"
    return None


def _overdue_checks(checks: Sequence[Fields], when: str) -> str | None:
    """Name the open checks whose date has passed: the dashboard shows them as still coming."""
    overdue = [
        str(check.get("id"))
        for check in checks
        if check.get("status", "open") == "open" and check.get("due") and str(check["due"]) <= when
    ]
    return f"open checks past due: {', '.join(overdue)}" if overdue else None


def moved_on_event_alone(review: Fields) -> bool:
    """Tell whether a review moved the view on a named event with no judged check behind it."""
    grounds = mapping(review.get("grounds"))
    moved = review.get("change") in MOVES_THE_VIEW
    return moved and bool(grounds.get("event")) and not grounds.get("checks")
