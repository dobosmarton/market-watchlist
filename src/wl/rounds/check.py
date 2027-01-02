"""Run a round's checks: one line each, pass, fail or skip, and below a fail what to fix.

The round is ready to publish once none fails: the notes files load, the changed pages are in
order, no open check's day has passed, the pages follow the watchlist, the industry files are
fresh, the verifiers' verdicts leave nothing open, the dashboard's data builds, and the public
checkout names no private company.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import duckdb
import yaml

from wl.config import load_watchlist
from wl.rounds.dashboard.build import build
from wl.rounds.folder import DASHBOARD_MANIFEST, previous_manifest, record_pass
from wl.rounds.industry_files import flags_by_industry
from wl.rounds.page_format import RETIRED as RETIRED_HEADING
from wl.rounds.pages import check_changed_pages
from wl.rounds.private_names import names_in_changes
from wl.rounds.values import items, text, yaml_fields
from wl.rounds.verdicts import judge_round
from wl.rounds.workspace import files_in
from wl.sources.base import ProviderError
from wl.sources.research import parse_note
from wl.store import Store

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import date, datetime

    from wl.rounds.workspace import Round, Workspace

type Outcome = Literal["pass", "fail", "skip"]
type Step = Callable[[Workspace, Round, date], Result]

# this public checkout, whose changes must name no private company: the owner's own files can lie
# in another folder (WL_PRIVATE_DIR), where the names belong
CHECKOUT = Path(__file__).resolve().parents[3]
OUTPUT_LINES = 12  # lines shown below a failing step
INDENT = "    "
ANSWERED_BY = {"results": "with the results of", "day": "due by"}  # as marts.check_dates has it
PYDANTIC_LINK = "errors.pydantic.dev"
# what a step can meet in the owner's files, the store or the checkout: its fail, not a crash
EXPECTED_ERRORS = (
    ValueError, KeyError, TypeError, OSError, yaml.YAMLError, duckdb.Error,
    subprocess.CalledProcessError,
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Result:
    outcome: Outcome
    summary: str
    output: tuple[str, ...] = ()  # shown below the line on a fail


@dataclass(frozen=True, slots=True)
class Report:
    results: dict[str, Result]  # by the step's name

    @property
    def passed(self) -> bool:
        return all(result.outcome != "fail" for result in self.results.values())

    @property
    def skipped(self) -> tuple[str, ...]:
        return tuple(name for name, result in self.results.items() if result.outcome == "skip")

    def lines(self) -> list[str]:
        return [line for name, result in self.results.items() for line in _lines(name, result)]


def check(workspace: Workspace, round_: Round, now: datetime) -> Report:
    """Run every step and record a pass in the round's checked.json."""
    results = {name: _run(step, workspace, round_, now.date()) for name, step in STEPS.items()}
    report = Report(results)
    if report.passed:
        record_pass(round_, report.skipped, now)
    return report


def _run(step: Step, workspace: Workspace, round_: Round, today: date) -> Result:
    try:
        return step(workspace, round_, today)
    except EXPECTED_ERRORS as error:
        return Result("fail", type(error).__name__, tuple(str(error).splitlines()))


def _lines(name: str, result: Result) -> list[str]:
    head = f"{result.outcome:4}  {name:15} {result.summary}"
    if result.outcome != "fail":
        return [head]
    more = len(result.output) - OUTPUT_LINES
    return [
        head,
        *(f"{INDENT}{line}" for line in result.output[:OUTPUT_LINES]),
        *([f"{INDENT}... and {more} more lines"] if more > 0 else []),
    ]


# ---------------------------------------------------------------- the steps
def research_files(workspace: Workspace, _round: Round, _today: date) -> Result:
    """Load every notes file as `wl refresh research` does."""
    directory = workspace.settings.research_dir
    files = sorted(directory.glob("*.yaml"))
    if not files:
        return Result("fail", f"no research files in {directory}")
    broken = {path.name: error for path in files if (error := load_error(path))}
    if not broken:
        return Result("pass", f"{len(files)} load")
    output = tuple(
        line
        for name, (first, *rest) in broken.items()
        for line in (f"{name}: {first}", *(f"  {more}" for more in rest))
    )
    return Result("fail", f"{len(broken)} of {len(files)} do not load", output)


def load_error(path: Path) -> list[str]:
    """Return why a notes file does not load, line by line; nothing when it does."""
    try:
        parse_note(path.stem, path)
    except (ProviderError, yaml.YAMLError, OSError, ValueError) as error:
        message = str(error).removeprefix(f"{path}: ")
        lines = [line.strip() for line in message.splitlines() if PYDANTIC_LINK not in line]
        return [line for line in lines if line] or [type(error).__name__]
    return []


def pages(workspace: Workspace, round_: Round, _today: date) -> Result:
    checks = check_changed_pages(workspace, round_)
    failed = [page for page in checks if not page.passed]
    changed = sum(page.state == "checked" for page in checks)
    if failed:
        output = tuple(line for page in failed for line in page.lines())
        return Result("fail", f"{len(failed)} of {changed} changed fail", output)
    return Result("pass", f"{changed} changed, {len(checks) - changed} unchanged")


def open_checks(workspace: Workspace, round_: Round, _today: date) -> Result:
    """Name the open checks whose day passed before the round: they show as still coming."""
    with Store.open(workspace.settings, read_only=True) as store:
        (count,) = store.query(
            "SELECT count(*) AS waiting, count(*) FILTER (WHERE date IS NULL) AS undated "
            "FROM check_dates WHERE status = 'open'"
        )
        overdue = store.query(
            "SELECT slug, id, date, answered_by FROM check_dates "
            "WHERE status = 'open' AND date < ? ORDER BY slug, date, id",
            [round_.day],
        )
    counts = f"{count['waiting']} open, {count['undated']} without a date"
    if not overdue:
        return Result("pass", counts)
    output = tuple(
        f"{row['slug']}: {row['id']}, {ANSWERED_BY[text(row, 'answered_by')]} {row['date']}"
        for row in overdue
    )
    return Result("fail", f"{counts}; {len(overdue)} overdue", output)


def selection(workspace: Workspace, _round: Round, _today: date) -> Result:
    """Check that the workspace follows the watchlist: who joined, and who retired."""
    watchlist = load_watchlist(workspace.settings.watchlist_path)
    in_industry = {
        slug for path in workspace.settings.industries_dir.glob("*.yaml") for slug in _members(path)
    }
    listed = [
        *((c, "no page in companies/") for c in watchlist.companies
          if not workspace.page(c.slug).is_file()),
        *((c, "in no industry file") for c in watchlist.companies if c.slug not in in_industry),
        *((c, "retired, but its page is still in companies/") for c in watchlist.retired
          if workspace.page(c.slug).exists()),
        *((c, f"no `{RETIRED_HEADING}{c.retired_on}` in companies/retired/")
          for c in watchlist.retired
          if f"{RETIRED_HEADING}{c.retired_on}"
          not in _text_lines(workspace.page(c.slug, retired=True))),
    ]  # fmt: skip
    counts = f"{len(watchlist.companies)} listed, {len(watchlist.retired)} retired"
    if listed:
        output = tuple(f"{company.slug}: {problem}" for company, problem in listed)
        return Result("fail", f"{counts}; {len(listed)} not filed", output)
    return Result("pass", counts)


def _members(industry: Path) -> list[str]:
    return [str(slug) for slug in items(yaml_fields(industry).get("companies"))]


def _text_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def industries(workspace: Workspace, round_: Round, _today: date) -> Result:
    found = flags_by_industry(workspace.settings.industries_dir, round_.day)
    flagged = tuple(f"{key}: {'; '.join(flags)}" for key, flags in found.items() if flags)
    if flagged:
        return Result("fail", f"{len(flagged)} of {len(found)} flagged", flagged)
    return Result("pass", f"{len(found)} files ok")


def verdicts(_workspace: Workspace, round_: Round, _today: date) -> Result:
    if not files_in(round_.verdicts):
        return Result("skip", "no verdicts yet")
    judged = judge_round(round_)
    open_pages = tuple(
        f"{page.slug}: {'; '.join(page.failures)}" for page in judged.pages if page.failures
    )
    return Result("pass" if judged.passed else "fail", judged.lines()[-1], open_pages)


def dashboard_data(workspace: Workspace, round_: Round, today: date) -> Result:
    with Store.open(workspace.settings, read_only=True) as store:
        built = build(store, workspace, round_.dash, today)
    since = previous_manifest(workspace, round_.day, DASHBOARD_MANIFEST)
    changed = (
        f"{len(built.changed_since(since))} changed since the last round"
        if since
        else "no earlier round's manifest, so every file is new"
    )
    return Result("pass", f"{len(built.manifest)} files; {changed}")


def private_names(workspace: Workspace, _round: Round, _today: date) -> Result:
    names = names_in_changes(workspace.settings, CHECKOUT)
    if names:
        return Result("fail", f"{len(names)} in the uncommitted changes", tuple(names))
    return Result("pass", "none in the uncommitted changes")


STEPS: dict[str, Step] = {
    "research files": research_files,
    "pages": pages,
    "open checks": open_checks,
    "selection": selection,
    "industries": industries,
    "verdicts": verdicts,
    "dashboard data": dashboard_data,
    "private names": private_names,
}
