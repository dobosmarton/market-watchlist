"""Start a round's folder and say how far it is.

A round's files live in ``rounds/<date>/`` of the workspace, not in a session's temp folder,
which can be cleared mid-round. Starting one copies the pages and notes into its ``backup/``.
Nothing here overwrites a backup or deletes a file.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from wl.rounds.workspace import files_in

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace

DASHBOARD_MANIFEST = "dash/manifest.json"
NOTION_MANIFEST = "notion/manifest.json"
NAME_WIDTH = 12  # the label column of a round's status
BYTES_PER_MB = 1e6


@dataclass(frozen=True, slots=True)
class Pass:
    at: datetime
    skipped: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Checked:
    """checked.json: every time the round's check passed, oldest first."""

    round_date: date
    passes: tuple[Pass, ...] = ()


CHECKED_JSON = TypeAdapter(Checked)


@dataclass(frozen=True, slots=True)
class _Source:
    """A folder whose files a round backs up."""

    folder: Path
    pattern: str
    required: bool = True


def _backed_up(workspace: Workspace) -> dict[str, _Source]:
    """Return each backup folder's source."""
    settings = workspace.settings
    return {
        "companies": _Source(workspace.companies, "*.md"),
        "research": _Source(settings.research_dir, "*.yaml"),
        "event_notes": _Source(workspace.event_notes, "*.yaml"),
        "industries": _Source(settings.industries_dir, "*.yaml"),
        "candidates": _Source(settings.candidates_dir, "*.yaml", required=False),
    }


def _working_folders(round_: Round) -> tuple[Path, ...]:
    return (round_.briefs, round_.claims, round_.verdicts, round_.notion, round_.dash)


# ---------------------------------------------------------------- start
def start(workspace: Workspace, day: date) -> list[str]:
    """Create the round's folder with its backups and empty working folders."""
    round_ = workspace.round(day)
    if round_.folder.exists():
        msg = f"{round_.folder} exists: start makes a new round only, and never writes into one"
        raise FileExistsError(msg)
    sources = _backed_up(workspace)
    missing = [str(s.folder) for s in sources.values() if s.required and not s.folder.is_dir()]
    if missing:
        msg = f"no folder {', '.join(missing)}: nothing was created"
        raise FileNotFoundError(msg)

    lines = [f"created {round_.folder}"]
    for kind, source in sources.items():
        count = _copy_files(source, round_.backup / kind)
        lines.append(f"backup/{kind:12} {count:3} files from {source.folder}")
    for path in (workspace.settings.watchlist_path, workspace.settings.selection_path):
        if path.is_file():
            shutil.copy2(path, round_.backup / path.name)
            lines.append(f"backup/{path.name}")
    working = _working_folders(round_)
    for folder in working:
        folder.mkdir()
    return [*lines, f"empty: {', '.join(folder.name for folder in working)}"]


def _copy_files(source: _Source, target: Path) -> int:
    target.mkdir(parents=True)
    files = [path for path in source.folder.glob(source.pattern) if path.is_file()]
    for path in files:
        shutil.copy2(path, target / path.name)
    return len(files)


# ---------------------------------------------------------------- the passes of the check
def record_pass(round_: Round, skipped: tuple[str, ...], now: datetime) -> None:
    """Add a pass to checked.json, keeping the earlier ones."""
    passes = (*passes_of(round_), Pass(at=now, skipped=skipped))
    checked = Checked(round_date=round_.day, passes=passes)
    round_.checked.write_bytes(CHECKED_JSON.dump_json(checked, indent=2) + b"\n")


def passes_of(round_: Round) -> tuple[Pass, ...]:
    if not round_.checked.is_file():
        return ()
    return CHECKED_JSON.validate_json(round_.checked.read_bytes()).passes


# ---------------------------------------------------------------- status
def previous_manifest(workspace: Workspace, day: date, manifest: str) -> Path | None:
    """Return the manifest of the latest round before `day` that has one."""
    earlier = (r.folder / manifest for r in reversed(workspace.all_rounds()) if r.day < day)
    return next((path for path in earlier if path.is_file()), None)


def status(workspace: Workspace, day: date) -> list[str]:
    round_ = workspace.round(day).existing()
    backups = " · ".join(
        f"{kind} {len(files_in(round_.backup / kind))}" for kind in _backed_up(workspace)
    )
    dash, notion = (
        previous_manifest(workspace, day, name) for name in (DASHBOARD_MANIFEST, NOTION_MANIFEST)
    )
    rows = [
        ("backup", backups),
        *((folder.name, _filled(folder)) for folder in _working_folders(round_)),
        (round_.scope.name, "written" if round_.scope.is_file() else "not yet"),
        ("check", _last_pass(round_)),
        ("previous", f"dashboard manifest {dash or 'none'}"),
        ("", f"Notion manifest {notion or 'none'}"),
    ]
    size = f"{round_.folder} ({_size(round_.folder)})"
    return [size, *(f"{name:{NAME_WIDTH}} {value}" for name, value in rows)]


def overview(workspace: Workspace) -> list[str]:
    """List every round with its size and when its check last passed."""
    return [
        f"{round_.day}  {_size(round_.folder):>9}  {_last_pass(round_)}"
        for round_ in workspace.all_rounds()
    ] or [f"no round folders in {workspace.rounds}"]


def _last_pass(round_: Round) -> str:
    passes = passes_of(round_)
    if not passes:
        return "never passed"
    last = passes[-1]
    skipped = f" ({', '.join(last.skipped)} skipped)" if last.skipped else ""
    return f"passed {last.at.astimezone(UTC):%Y-%m-%d %H:%M} UTC{skipped}"


def _filled(folder: Path) -> str:
    if not folder.is_dir():
        return "missing"
    count = len(files_in(folder))
    return "empty" if not count else f"{count} file{'' if count == 1 else 's'}"


def _size(folder: Path) -> str:
    return f"{sum(path.stat().st_size for path in files_in(folder)) / BYTES_PER_MB:.1f} MB"
