"""The claims step on a workspace: which pages it writes, and what a rerun does."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from wl.rounds.claim_files import extract_claims

from .conftest import PREVIOUS, ROUND, put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace
    from wl.store import Store

SOURCE = "https://ir.acme.example/q4"


def page(revenue: str, day: str = str(ROUND)) -> str:
    return f"""\
# ACME Corp (ACME)

## Research update: {day}

**Latest period reviewed:** Q4 2029 · **Primary source:** [Q4 report]({SOURCE})

**Reported evidence**

- Q4 revenue {revenue} ([release]({SOURCE})).
- Order intake of 1,200 units ([release]({SOURCE})).

## Research update: {PREVIOUS}

**Reported evidence**

- Orders of 900 units.
"""


def ids(path: Path, key: str) -> list[str]:
    return [entry["id"] for entry in json.loads(path.read_bytes())[key]]


def test_an_updated_page_gets_a_claims_file(
    loaded: Store, workspace: Workspace, round_: Round
) -> None:
    put(workspace.page("acme"), page("$120.5m"))

    lines = extract_claims(loaded, workspace, round_)

    assert ids(round_.claims / "acme.json", "claims") == ["acme-1", "acme-2"]
    assert lines[-1].startswith("pages 1 (skipped 0 with an older update), claims 2")


def test_a_page_with_an_older_update_is_left_out(
    loaded: Store, workspace: Workspace, round_: Round
) -> None:
    lines = extract_claims(loaded, workspace, round_)

    assert not (round_.claims / "acme.json").exists()
    assert lines == [lines[-1]]


def test_a_rerun_asks_again_only_for_the_claim_that_changed(
    loaded: Store, workspace: Workspace, round_: Round
) -> None:
    put(workspace.page("acme"), page("$120.5m"))
    extract_claims(loaded, workspace, round_)
    verdicts = round_.verdicts / "acme.json"
    put(verdicts, json.dumps({"verdicts": [{"id": "acme-1"}, {"id": "acme-2"}]}))
    put(workspace.page("acme"), page("$121.0m"))

    lines = extract_claims(loaded, workspace, round_)

    assert ids(verdicts, "verdicts") == ["acme-2"]
    assert "    old verdicts dropped, verify again: acme-1" in lines
