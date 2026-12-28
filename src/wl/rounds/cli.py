"""The `wl round` commands, in the order of docs/research-round/README.md."""

from __future__ import annotations

import subprocess
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import duckdb
import typer
import yaml

from wl.config import load_watchlist
from wl.rounds import (
    claim_files,
    data_briefs,
    folder,
    industry_files,
    introductions,
    notion,
    pages,
    private_names,
    retired_pages,
    scope_brief,
    verdicts,
)
from wl.rounds.scope import load_scope, scope_of, write_scope
from wl.rounds.workspace import Workspace
from wl.settings import Settings
from wl.store import Store

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable

    from wl.rounds.workspace import Round

app = typer.Typer(no_args_is_help=True, help="Research rounds: prepare, check and publish one.")
dashboard = typer.Typer(no_args_is_help=True, help="Build and publish the round's dashboard.")
app.add_typer(dashboard, name="dashboard")

# what a step can meet in the owner's files, the store (a refresh holds it) or the checkout
REFUSALS = (ValueError, OSError, yaml.YAMLError, duckdb.Error, subprocess.CalledProcessError)

# plain aliases: typer does not read the `type` statement
Day = Annotated[date, typer.Argument(parser=date.fromisoformat, metavar="ROUND_DATE")]
Lists = Annotated[Path, typer.Option(help="The collection as `db_list` saved it.")]
Answers = Annotated[list[Path], typer.Option(help="Saved `upload_asset` answers.")]


@contextmanager
def _refusal_shown() -> Generator[None]:
    """Print why a step cannot go on and exit with 1."""
    try:
        yield
    except REFUSALS as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


def _show(lines: Iterable[str]) -> None:
    typer.echo("\n".join(lines))


def _exit_unless(passed: bool) -> None:  # noqa: FBT001  (the outcome of a check)
    if not passed:
        raise typer.Exit(1)


def _workspace() -> Workspace:
    return Workspace.of(Settings())


def _started(workspace: Workspace, day: date) -> Round:
    return workspace.round(day).existing()


def _read_store(workspace: Workspace) -> Store:
    return Store.open(workspace.settings, read_only=True)


# ---------------------------------------------------------------- the round's folder
@app.command()
def start(day: Day) -> None:
    """Create rounds/<date>/ with backups of the pages and notes, and empty working folders."""
    with _refusal_shown():
        _show(folder.start(_workspace(), day))


@app.command()
def status(
    day: Annotated[
        date | None, typer.Argument(parser=date.fromisoformat, metavar="[ROUND_DATE]")
    ] = None,
) -> None:
    """Say how far a round is, or without a date list every round."""
    workspace = _workspace()
    with _refusal_shown():
        _show(folder.status(workspace, day) if day else folder.overview(workspace))


@app.command()
def check(day: Day) -> None:
    """Run all of the round's checks; exit 1 on any fail."""
    from wl.rounds.check import check as run_checks  # noqa: PLC0415  (loads the MCP server)

    workspace = _workspace()
    with _refusal_shown():
        report = run_checks(workspace, _started(workspace, day), datetime.now(UTC))
    _show(report.lines())
    _exit_unless(report.passed)


# ---------------------------------------------------------------- before the agents
@app.command()
def scope(day: Day) -> None:
    """Decide which companies the round reviews in full, and why (scope.json)."""
    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        round_ = _started(workspace, day)
        found = scope_of(store, day)
        write_scope(found, round_.scope)
        typer.echo(scope_brief.table(found))


@app.command("scope-brief")
def scope_brief_text(day: Day) -> None:
    """Print the round brief's "Where to spend the time" section from scope.json."""
    with _refusal_shown():
        found = load_scope(_started(_workspace(), day).scope)
        typer.echo(scope_brief.brief(found))


@app.command("data-briefs")
def data_briefs_(
    day: Day,
    everyone: Annotated[bool, typer.Option("--all", help="Not only `full` ones.")] = False,  # noqa: FBT002
) -> None:
    """Write a data brief per company that the round reviews in full."""
    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        round_ = _started(workspace, day)
        found = load_scope(round_.scope)
        watchlist = load_watchlist(workspace.settings.watchlist_path)
        wanted = found if everyone else found.in_full()
        _show(data_briefs.write_briefs(store, watchlist, wanted, round_.briefs))


# ---------------------------------------------------------------- what the agents wrote
@app.command("pages")
def pages_(
    day: Day,
    first: Annotated[bool, typer.Option("--first", help="The pages of new companies.")] = False,  # noqa: FBT002
) -> None:
    """Check the pages the round changed against their backups; exit 1 on any fail."""
    workspace = _workspace()
    with _refusal_shown():
        round_ = _started(workspace, day)
        checking = pages.check_first_pages if first else pages.check_changed_pages
        checks = checking(workspace, round_)
    _show(pages.report(checks))
    _exit_unless(all(page.passed for page in checks))


@app.command()
def intros() -> None:
    """Check every page's introduction and key facts; exit 1 on any fail."""
    with _refusal_shown():
        found = introductions.problems_by_page(_workspace())
    _show(introductions.report(found))
    _exit_unless(not any(found.values()))


@app.command("apply-intros")
def apply_intros(directory: Path) -> None:
    """Write the introductions of a folder of <slug>.json files into their pages."""
    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        watchlist = load_watchlist(workspace.settings.watchlist_path)
        written = introductions.apply(
            workspace,
            directory,
            introductions.listings_of(watchlist),
            introductions.revenues_of(store, watchlist),
        )
    typer.echo(f"wrote {len(written)}: {', '.join(written)}")


@app.command()
def industries(
    today: Annotated[
        date | None, typer.Option("--on", parser=date.fromisoformat, help="Judge ages on this day.")
    ] = None,
) -> None:
    """Say which industry files need a new reading, report figures or a sector."""
    settings = Settings()
    on = today or datetime.now(UTC).date()
    with _refusal_shown():
        found = industry_files.flags_by_industry(settings.industries_dir, on)
    _show(f"{key:28} {'; '.join(flags) or 'ok'}" for key, flags in found.items())


@app.command()
def claims(day: Day) -> None:
    """Write the claims of the round's updates for the verifier agents (claims/)."""
    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        _show(claim_files.extract_claims(store, workspace, _started(workspace, day)))


@app.command("verdicts")
def verdicts_(day: Day, slugs: Annotated[list[str] | None, typer.Argument()] = None) -> None:
    """Judge the round, or the pages named, on the verifiers' verdicts; exit 1 while it is open."""
    with _refusal_shown():
        judged = verdicts.judge_round(_started(_workspace(), day), slugs or ())
    _show(judged.lines())
    _exit_unless(judged.passed)


# ---------------------------------------------------------------- after the round
@app.command("retire-pages")
def retire_pages() -> None:
    """Move the pages of companies that left the watchlist, or came back, to their place."""
    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        watchlist = load_watchlist(workspace.settings.watchlist_path)
        moved = retired_pages.file_pages(
            workspace, watchlist, lambda slug: retired_pages.remembered(store, slug)
        )
    _show(moved or ["nothing to move"])


@app.command("notion")
def notion_(
    day: Day,
    since: Annotated[
        Path | None, typer.Option(help="The last push's manifest; default: the last round's.")
    ] = None,
) -> None:
    """Write the pages for Notion (notion/) and name those that changed since the last push."""
    workspace = _workspace()
    with _refusal_shown():
        round_ = _started(workspace, day)
        last_push = since or folder.previous_manifest(workspace, day, folder.NOTION_MANIFEST)
        _show(notion.export(workspace, round_.notion, last_push))


@app.command()
def names(checkout: Annotated[Path, typer.Argument()] = Path()) -> None:
    """Look for private company names in a checkout's uncommitted changes; exit 1 on any."""
    with _refusal_shown():
        found = private_names.names_in_changes(Settings(), checkout)
    _show(found or ["no private names"])
    _exit_unless(not found)


# ---------------------------------------------------------------- the dashboard
@dashboard.command("build")
def build_dashboard(day: Day) -> None:
    """Build the data files (dash/) and say which changed since the last round's."""
    from wl.rounds.dashboard.build import build  # noqa: PLC0415  (loads the MCP server)

    workspace = _workspace()
    with _refusal_shown(), _read_store(workspace) as store:
        round_ = _started(workspace, day)
        built = build(store, workspace, round_.dash, datetime.now(UTC).date())
        previous = folder.previous_manifest(workspace, day, folder.DASHBOARD_MANIFEST)
        changed = built.changed_since(previous) if previous else list(built.manifest)
    _show([
        *built.note_gaps,
        *(f"{name} {rows}" for name, rows in built.rows.items()),
        f"changed {len(changed)} of {len(built.manifest)}: {', '.join(changed) or 'none'}",
    ])  # fmt: skip


@dashboard.command()
def prepare(day: Day, datasets: Lists, files: Lists) -> None:
    """Plan the publish and print the files to upload."""
    from wl.rounds.dashboard import publish  # noqa: PLC0415  (loads the MCP server)

    workspace = _workspace()
    with _refusal_shown():
        round_ = _started(workspace, day)
        _show(publish.prepare(publish.Places.of(workspace), round_, datasets, files))


@dashboard.command()
def writes(day: Day, answers: Answers) -> None:
    """Write the documents to send and print the call that sends them."""
    from wl.rounds.dashboard import publish  # noqa: PLC0415  (loads the MCP server)

    workspace = _workspace()
    with _refusal_shown():
        round_ = _started(workspace, day)
        places = publish.Places.of(workspace)
        _show(publish.writes(places, round_, answers, datetime.now(UTC)))


@dashboard.command()
def verify(day: Day, datasets: Lists, files: Lists) -> None:
    """Compare the dashboard with what was sent, and record it as published."""
    from wl.rounds.dashboard import publish  # noqa: PLC0415  (loads the MCP server)

    workspace = _workspace()
    with _refusal_shown():
        round_ = _started(workspace, day)
        _show(publish.verify(publish.Places.of(workspace), round_, datasets, files))


@dashboard.command()
def adopt(datasets: Lists, files: Lists, answers: Answers) -> None:
    """Record what the dashboard holds now: a first run, or an online edit copied back."""
    from wl.rounds.dashboard import publish  # noqa: PLC0415  (loads the MCP server)

    with _refusal_shown():
        _show(publish.adopt(publish.Places.of(_workspace()), datasets, files, answers))
