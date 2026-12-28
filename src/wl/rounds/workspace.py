"""Where the owner's pages, notes and rounds are, and what a round's folder holds."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from pathlib import Path

    from wl.settings import Settings

RETIRED = "retired"  # the folder, in companies/ and event_notes/, of what left the watchlist


@dataclass(frozen=True, slots=True)
class Round:
    """A round's folder, named after its date; each step writes its files there."""

    folder: Path
    day: date

    @property
    def backup(self) -> Path:
        return self.folder / "backup"

    @property
    def scope(self) -> Path:
        return self.folder / "scope.json"

    @property
    def briefs(self) -> Path:
        return self.folder / "briefs"

    @property
    def claims(self) -> Path:
        return self.folder / "claims"

    @property
    def verdicts(self) -> Path:
        return self.folder / "verdicts"

    @property
    def notion(self) -> Path:
        return self.folder / "notion"

    @property
    def dash(self) -> Path:
        return self.folder / "dash"

    @property
    def publish(self) -> Path:
        return self.folder / "publish"

    @property
    def checked(self) -> Path:
        return self.folder / "checked.json"

    def existing(self) -> Self:
        """Return the round, or refuse one that was not started."""
        if not self.folder.is_dir():
            msg = f"no round folder {self.folder}: run `wl round start {self.day}` first"
            raise FileNotFoundError(msg)
        return self


@dataclass(frozen=True, slots=True)
class Workspace:
    """The private folder with the company pages, and the owner's files beside the code."""

    root: Path
    settings: Settings

    @classmethod
    def of(cls, settings: Settings) -> Self:
        return cls(settings.workspace_dir.resolve(), settings)

    @property
    def companies(self) -> Path:
        return self.root / "companies"

    @property
    def event_notes(self) -> Path:
        return self.root / "event_notes"

    @property
    def rounds(self) -> Path:
        return self.root / "rounds"

    @property
    def readme(self) -> Path:
        return self.root / "README.md"

    @property
    def notion_ids(self) -> Path:
        return self.root / "notion_manifest.json"

    @property
    def source_classes(self) -> Path:
        """The owner's own list of sources, beside the one in this package."""
        return self.root / "source_classes.yaml"

    @property
    def glossary(self) -> Path:
        """The dashboard's words on the companies themselves, put into its page on publishing."""
        return self.root / "dashboard" / "glossary.html"

    @property
    def published(self) -> Path:
        """What the dashboard held after the last verified publish."""
        return self.root / "dashboard" / "published.json"

    def page(self, slug: str, *, retired: bool = False) -> Path:
        return self._place(self.companies, f"{slug}.md", retired=retired)

    def event_note(self, slug: str, *, retired: bool = False) -> Path:
        return self._place(self.event_notes, f"{slug}.yaml", retired=retired)

    def round(self, day: date) -> Round:
        return Round(self.rounds / day.isoformat(), day)

    def all_rounds(self) -> list[Round]:
        """List the round folders, oldest first; a folder not named after a date is none."""
        found = [
            Round(folder, day)
            for folder in self.rounds.glob("*")
            if (day := _date_of(folder)) is not None
        ]
        return sorted(found, key=lambda round_: round_.day)

    @staticmethod
    def _place(folder: Path, name: str, *, retired: bool) -> Path:
        return folder / RETIRED / name if retired else folder / name


def _date_of(folder: Path) -> date | None:
    if not folder.is_dir():
        return None
    try:
        return date.fromisoformat(folder.name)
    except ValueError:
        return None


def files_in(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file()] if folder.is_dir() else []
