"""The dashboard's checks and calendar, each event with why it matters from ``event_notes/``."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter

from wl.rounds.values import day, text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from wl.rounds.dashboard.sources import Sources
    from wl.rounds.values import Fields
    from wl.store import Row

MOVED_WITHIN_DAYS = 45  # a results or dividend estimate that moved keeps its note
EVENT = "event"  # its date is its identity, where an estimate's can move
# a trial's estimated completion from the registry: its title says what it is, so a note for it
# is welcome but never asked for (a biotech has many such dates, years ahead)
REGISTRY = "clinicaltrials"


class EventNote(BaseModel):
    """Why a dated event matters and what we look for in it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    date: date
    kind: str
    why: str
    watch: str


NOTES_YAML = TypeAdapter(tuple[EventNote, ...])


def checks(sources: Sources) -> list[Row]:
    return sources.store.query("""
        SELECT k.slug || '|' || k.id AS key, k.slug, c.name AS company, k.id, k.question,
               k.date, k.answered_by, k.estimated, k.results_for, k.status, k.result, k.judged
        FROM check_dates AS k JOIN companies AS c USING (slug)
        ORDER BY k.status <> 'open', k.date NULLS LAST, k.slug, k.id
    """)


def calendar(sources: Sources) -> list[Row]:
    notes = read_notes(sources.workspace.event_notes)
    return [
        {**event, "why": note.why if note else None, "watch": note.watch if note else None}
        for event in _events(sources)
        for note in [note_for(event, notes)]
    ]


def note_gaps(sources: Sources) -> list[str]:
    """Name the coming events without a note, and the notes whose event is gone."""
    notes = read_notes(sources.workspace.event_notes)
    noted = [(event, note_for(event, notes)) for event in _events(sources)]
    used = {(text(event, "slug"), note) for event, note in noted if note}
    return [
        *(
            f"  no event note: {event['slug']} {event['date']} {event['kind']}: {event['title']}"
            for event, note in noted
            if note is None and event["source"] != REGISTRY and day(event, "date") >= sources.today
        ),
        *(
            f"  event note without an event: {slug} {note.date} {note.kind}"
            for slug, of_company in notes.items()
            for note in of_company
            if note.date >= sources.today and (slug, note) not in used
        ),
    ]


def _events(sources: Sources) -> list[Row]:
    events = sources.store.query(
        """
        SELECT concat_ws('|', slug, date, kind, source) AS key, slug, name AS company, date,
               kind, title, confirmed, source, url
        FROM calendar
        -- from the day before our first review, whose round used that day's closes
        WHERE date >= (SELECT min(date) - 1 FROM raw_reviews)
        ORDER BY date, slug, kind, source
        """
    )
    # the notes' record date is the ex-dividend day, so Yahoo's row for that day says nothing new
    ours = {(e["slug"], e["date"]) for e in events if e["source"] == "research"}
    return [
        e
        for e in events
        if (e["source"], e["kind"]) != ("yahoo", "ex_dividend")
        or (e["slug"], e["date"]) not in ours
    ]


def read_notes(directory: Path) -> dict[str, tuple[EventNote, ...]]:
    return {
        path.stem: NOTES_YAML.validate_python(
            yaml.safe_load(path.read_text(encoding="utf-8")) or []
        )
        for path in directory.glob("*.yaml")
    }


def note_for(event: Fields, notes: Mapping[str, Sequence[EventNote]]) -> EventNote | None:
    """Find an event's note: of its kind on its day, or near it where the date is an estimate."""
    when, kind = day(event, "date"), text(event, "kind")
    same_kind = [note for note in notes.get(text(event, "slug"), ()) if note.kind == kind]
    exact = next((note for note in same_kind if note.date == when), None)
    if exact or kind == EVENT:
        return exact
    near = [note for note in same_kind if _days_apart(note, when) <= MOVED_WITHIN_DAYS]
    return min(near, key=lambda note: _days_apart(note, when), default=None)


def _days_apart(note: EventNote, when: date) -> int:
    return abs((note.date - when).days)
