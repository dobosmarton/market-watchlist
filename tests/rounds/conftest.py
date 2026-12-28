"""A made-up workspace: the owner's pages, notes and rounds beside the code."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.conftest import make_company, with_industry, with_notes
from wl.rounds.folder import start
from wl.rounds.workspace import Workspace

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from wl.rounds.workspace import Round
    from wl.settings import Settings
    from wl.store import Store

ROUND = date(2030, 3, 15)
PREVIOUS = date(2030, 3, 8)
# ACME's page after the review of 7 Nov 2026 in research.example/acme.yaml
PAGE = """\
# ACME Corp (ACME)

**Research status:** Q3 reviewed · **As of:** 2026-11-07 · **Theme:** Widgets

## Business and market question

Acme makes [widgets](https://example.com/acme) for **water** utilities.

**Key facts:** Headquarters: Rotterdam · Founded: 1921

**Thesis to test:** Can service grow faster than equipment?

## Signals to track

Order intake.

## Research update: 2026-11-07

**Latest period reviewed:** Q3 2026

**Reported evidence**

- Orders down 6%.

**News since last update**

- No company news.

**Price and market snapshot**

- NYSE close **$50.00** on 2026-10-27.

**Interpretation (inference)**

Weaker.

**What to check next**

Q4 results.

## Risks to investigate

The order guide.

## Metric history

| Period end | Metric | Value | Unit | Source | Note |
| --- | --- | --- | --- | --- | --- |
| Q3 2026 | Order intake | 940 | units | [Q3 report](https://example.com/q3) | Down 6% |

## Evidence and decision log

| Date | New evidence | Source | Effect on assessment |
| --- | --- | --- | --- |
| 2026-10-01 | Set up. | None | Scope only. |
| 2026-11-07 | **Orders** fell again. | [Q3 report](https://example.com/q3) | Weakened. |
"""


def watchlist_yaml(*listed: str, retired: Sequence[str] = ()) -> str:
    """Return a watchlist file with these companies, the retired ones having left in the round."""
    left = {"retired_on": ROUND, "reason": "Two weak years"}
    return yaml.safe_dump({
        "companies": [_entry(slug) for slug in listed],
        "retired": [_entry(slug) | left for slug in retired],
    })  # fmt: skip


def _entry(slug: str) -> dict[str, object]:
    return make_company(slug).model_dump(mode="json", exclude_none=True)


def put(path: Path, text: str) -> Path:
    """Write a file, with the folders above it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def workspace(settings: Settings) -> Workspace:
    """One listed company, with one file of each kind that a round backs up."""
    found = Workspace.of(settings)
    put(settings.watchlist_path, watchlist_yaml("acme"))
    put(found.page("acme"), PAGE)
    put(found.event_note("acme"), "[]\n")
    put(settings.research_dir / "acme.yaml", "thesis: Orders recover while the margin holds.\n")
    put(
        settings.industries_dir / "widgets-eu.yaml",
        "metric: price_cash\nsector: industrials\ncompanies: [acme]\n"
        "long_term: {reviewed: 2030-03-01}\nhype: {reviewed: 2030-03-01}\n",
    )
    put(settings.candidates_dir / "widget-ag.yaml", "name: Widget AG\nyahoo: WAG.DE\n")
    return found


@pytest.fixture
def round_(workspace: Workspace) -> Round:
    """Start the round of `ROUND` in the workspace."""
    start(workspace, ROUND)
    return workspace.round(ROUND)


@pytest.fixture
def noted(loaded: Store, workspace: Workspace, tmp_path: Path) -> Store:
    """Load ACME's figures, notes and industry, which its page in the workspace follows."""
    assert workspace.page("acme").is_file()
    with_notes(loaded)
    with_industry(loaded, tmp_path, sector="industrials")
    return loaded


@pytest.fixture
def noted_file(noted: Store) -> None:
    """Close the noted store, so that a step can open it itself."""
    noted.__exit__(None, None, None)
