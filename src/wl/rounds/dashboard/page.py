"""The dashboard's page files, as published: the public ones with the owner's glossary put in."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

PATTERNS = ("*.html", "*.css", "*.js")
# where the page takes the owner's words on the companies themselves, which this repo leaves out
GLOSSARY_MARK = "<!-- glossary -->"


def page_files(page_dir: Path, glossary: Path) -> dict[str, bytes]:
    """Return each page file's content by its name."""
    paths = sorted(path for pattern in PATTERNS for path in page_dir.glob(pattern))
    if not paths:
        msg = f"no page files in {page_dir}"
        raise FileNotFoundError(msg)
    return {path.name: _with_glossary(path, glossary) for path in paths}


def _with_glossary(path: Path, glossary: Path) -> bytes:
    text = path.read_text(encoding="utf-8")
    if GLOSSARY_MARK not in text:
        return text.encode()
    if not glossary.is_file():
        msg = f"{glossary} is missing: {path.name} takes its glossary from it (it may be empty)"
        raise FileNotFoundError(msg)
    return text.replace(GLOSSARY_MARK, glossary.read_text(encoding="utf-8").strip()).encode()
