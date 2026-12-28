"""A folder's ``manifest.json``: each file's name and the sha256 of its content.

Compared with an earlier one, it says which files changed: what to push to Notion, and what to
publish to the dashboard.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

MANIFEST = "manifest.json"
MANIFEST_JSON = TypeAdapter(dict[str, str])


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def write_manifest(folder: Path, digests: Mapping[str, str]) -> None:
    (folder / MANIFEST).write_text(json.dumps(digests, indent=2) + "\n", encoding="utf-8")


def read_manifest(path: Path) -> dict[str, str]:
    return MANIFEST_JSON.validate_json(path.read_bytes())


def changed_since(digests: Mapping[str, str], earlier: Path) -> list[str]:
    """Name the files that an earlier manifest lacks or holds with another content."""
    before = read_manifest(earlier)
    return [name for name, sha256 in digests.items() if before.get(name) != sha256]
