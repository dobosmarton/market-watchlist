"""Say how strong a source is, by the host of its link: ``source_classes.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from urllib.parse import urlsplit

import yaml

from wl.rounds.values import items, mapping

if TYPE_CHECKING:
    from collections.abc import Iterable

CLASSES_FILE = Path(__file__).with_name("source_classes.yaml")

type SourceClass = Literal["primary", "secondary", "weak"]
SOURCE_CLASSES: tuple[SourceClass, ...] = ("primary", "secondary", "weak")  # strongest first
WEAK: SourceClass = "weak"
UNKNOWN_HOST = WEAK


@dataclass(frozen=True, slots=True)
class SourceRules:
    entries: tuple[tuple[str, SourceClass], ...]  # a host, or host/path with * wildcards


def load_rules(owner: Path) -> SourceRules:
    """Read the package's list, then the owner's own beside the pages, which wins on a host."""
    shipped = _entries(CLASSES_FILE.read_text(encoding="utf-8"))
    own = _entries(owner.read_text(encoding="utf-8")) if owner.is_file() else {}
    return SourceRules(tuple((shipped | own).items()))


def rules_from(text: str) -> SourceRules:
    return SourceRules(tuple(_entries(text).items()))


def _entries(text: str) -> dict[str, SourceClass]:
    """Read each class's hosts and host/path patterns."""
    fields = mapping(yaml.safe_load(text))
    return {
        str(entry).lower(): name for name in SOURCE_CLASSES for entry in items(fields.get(name))
    }


def classify(url: str, rules: SourceRules) -> SourceClass:
    """Class a link by the longest entry that matches it, and an unknown host as weak."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    target = f"{host}{parts.path.lower()}"
    matching = [entry for entry in rules.entries if _matches(entry[0], host, target)]
    return max(matching, key=lambda entry: len(entry[0]))[1] if matching else UNKNOWN_HOST


def _matches(entry: str, host: str, target: str) -> bool:
    if "/" in entry:
        return fnmatchcase(target, entry.rstrip("*") + "*")
    return host == entry or host.endswith(f".{entry}")


def weakest(classes: Iterable[SourceClass]) -> SourceClass:
    return max(classes, key=SOURCE_CLASSES.index)
