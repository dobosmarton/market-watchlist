"""The package's list of sources, and the owner's own beside it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from wl.rounds.source_classes import classify, load_rules

from .conftest import put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.source_classes import SourceClass


@pytest.mark.parametrize(
    ("url", "source_class"),
    [
        ("https://www.sec.gov/Archives/x", "primary"),
        ("https://www.reuters.com/markets/x", "secondary"),
        ("https://unknown.example/x", "weak"),
    ],
)
def test_the_packages_list_classes_a_link(
    tmp_path: Path, url: str, source_class: SourceClass
) -> None:
    assert classify(url, load_rules(tmp_path / "none.yaml")) == source_class


def test_the_owners_list_wins_on_a_host(tmp_path: Path) -> None:
    own = put(tmp_path / "own.yaml", "primary: [acme.example]\nweak: [reuters.com]\n")
    rules = load_rules(own)
    assert classify("https://ir.acme.example/q4", rules) == "primary"
    assert classify("https://www.reuters.com/x", rules) == "weak"
