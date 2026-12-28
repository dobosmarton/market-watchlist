"""Private company names in a public checkout's uncommitted changes."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

import pytest

from wl.rounds.private_names import names_in, names_in_changes, private_words

from .conftest import put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.settings import Settings

LISTED = """
companies:
  - slug: widget-ag
    name: Widget Power AG
    group: Industrials
    isin: DE000A1EWWW0
    listing: {mic: XETR, ticker: WAG, ccy: EUR, yahoo: WAG.DE}
"""


def git(root: Path, *command: str) -> None:
    author = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    subprocess.run(["git", *author, *command], cwd=root, check=True)  # noqa: S603, S607


@pytest.fixture
def checkout(settings: Settings, tmp_path: Path) -> Path:
    """Make a public checkout with one commit, and the private list outside it."""
    put(settings.watchlist_path, LISTED)
    put(settings.candidates_dir / "gadget-co.yaml", "name: Gadget Co\nyahoo: GDG\n")
    root = tmp_path / "checkout"
    put(root / "notes.md", "Uses little power.\n")
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-qm", "Start")
    return root


def test_a_name_counts_with_its_longer_words_and_symbols(
    settings: Settings, checkout: Path
) -> None:
    assert checkout.is_dir()
    words = private_words(settings)
    assert {"widget power ag", "widget", "power", "wag.de", "de000a1ewww0", "gdg"} <= words
    assert not {"ag", "industrials", "xetr", "eur"} & words


@pytest.mark.parametrize(
    ("text", "found"),
    [("The Widget case", ["widget"]), ("Widgets", []), ("my-widget_x", ["widget"])],
)
def test_a_name_is_found_as_a_whole_word(text: str, found: list[str]) -> None:
    assert names_in(text, frozenset({"widget"})) == found


@pytest.mark.parametrize("name", ["notes.md", "new.md"], ids=["a changed file", "a new file"])
def test_a_name_in_a_change_is_found(settings: Settings, checkout: Path, name: str) -> None:
    put(checkout / name, "We hold GDG.\n")
    assert names_in_changes(settings, checkout) == ["gdg"]


def test_a_word_the_checkout_already_holds_is_no_name(settings: Settings, checkout: Path) -> None:
    put(checkout / "new.md", "More power.\n")
    assert names_in_changes(settings, checkout) == []
