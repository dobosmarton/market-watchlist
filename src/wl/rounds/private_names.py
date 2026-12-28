"""Look for the private watchlist's names in a checkout's uncommitted changes, new files included.

The repo is public and the watchlist is not, so no commit may name a company on it. Every value
of ``watchlist.yaml`` that identifies a company counts as a name, with the longer words in it,
and so do the companies looked at for a place and those with hand-entered figures.
"""

from __future__ import annotations

import re
import subprocess
from typing import TYPE_CHECKING

from wl.rounds.values import is_list, is_mapping, yaml_fields

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from wl.settings import Settings

# fields whose values are shared by many companies, or are ordinary words, and name none
COMMON_FIELDS = frozenset(
    {"mic", "ccy", "reporting_ccy", "group", "strategy", "prices", "financials", "reason"}
)
EXCLUDED = (":(exclude)ui/pnpm-lock.yaml", ":(exclude)uv.lock")
MIN_WORD_CHARS = 4  # a shorter word of a name is too common to look for
WORD_BREAK = re.compile(r"[\s\-_.,/()]+")


def names_in_changes(settings: Settings, checkout: Path) -> list[str]:
    """Return the private names in the checkout's uncommitted changes.

    A word the last commit's files already hold is an ordinary one ("energy", "group") that a
    company's name happens to share, so adding it again gives nothing away.
    """
    found = names_in(added_text(checkout), private_words(settings))
    ordinary = set(names_in(committed_text(checkout), frozenset(found))) if found else set[str]()
    return [name for name in found if name not in ordinary]


def names_in(text: str, words: frozenset[str]) -> list[str]:
    lowered = text.lower()
    return sorted(word for word in words if _whole_word(word).search(lowered))


def _whole_word(word: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])")


def private_words(settings: Settings) -> frozenset[str]:
    """Return every name of a private company, and the longer words in it, in lower case."""
    names = {
        *_identifying(yaml_fields(settings.watchlist_path)),
        *(path.stem for path in settings.manual_dir.glob("*.yaml")),
        *_candidates(settings.candidates_dir),
    }
    parts = {part for name in names for part in WORD_BREAK.split(name)}
    words = {*names, *(part for part in parts if len(part) >= MIN_WORD_CHARS)}
    return frozenset(word.lower() for word in words)


def _identifying(node: object, key: str = "") -> Iterator[str]:
    """Give the texts under a YAML node that identify a company."""
    if is_mapping(node):
        for name, value in node.items():
            yield from _identifying(value, str(name))
    elif is_list(node):
        for item in node:
            yield from _identifying(item, key)
    elif isinstance(node, str) and key not in COMMON_FIELDS:
        yield node


def _candidates(directory: Path) -> Iterator[str]:
    for path in directory.glob("*.yaml"):
        candidate = yaml_fields(path)
        yield from (path.stem, str(candidate["name"]), str(candidate["yahoo"]))


def added_text(checkout: Path) -> str:
    """Return the lines added since the last commit, staged or not, and the new files whole."""
    diff = _git(checkout, "diff", "HEAD", "--unified=0", "--", ".", *EXCLUDED)
    added = [
        line[1:]
        for line in diff.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]
    new = _git(checkout, "ls-files", "-z", "--others", "--exclude-standard").split("\0")
    files = [text for name in new if name for text in (name, (checkout / name).read_text("utf-8"))]
    return "\n".join([*added, *files])


def committed_text(checkout: Path) -> str:
    """Return every line of the last commit's text files."""
    return _git(checkout, "grep", "-I", "-h", "-e", "", "HEAD", "--", ".", *EXCLUDED)


def _git(checkout: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603  (git with arguments of our own)
        ["git", *args],  # noqa: S607  (the git on the path, as in the shell)
        cwd=checkout,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout
