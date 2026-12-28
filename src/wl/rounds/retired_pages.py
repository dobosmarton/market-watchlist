"""File the pages of the companies that left the watchlist, and of those that came back.

Run after the selection was applied. It compares the watchlist with the workspace and moves what
is out of place:

- a retired company's page still in companies/ gets a closing ``## Retired: <date>`` section (the
  rule, the reason, its last view and score) and the status "Retired"; the page moves to
  companies/retired/, its event notes to event_notes/retired/, its README row to the Retired
  table;
- a listed company's page in companies/retired/ moves back the same way, and keeps its closing
  sections as history. The round's next update sets its status again.

Links to and from a moved page follow it. A second run finds nothing to move. It never deletes a
page, and refuses to write over one.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wl.rounds.page_format import RETIRED as RETIRED_HEADING
from wl.rounds.page_format import STATUS
from wl.rounds.pages import MOVES_THE_VIEW
from wl.rounds.values import Fields, optional_number, text
from wl.rounds.workspace import RETIRED

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from wl.config import Company, RetiredCompany, Watchlist
    from wl.rounds.workspace import Workspace
    from wl.store import Store

STATUS_LINE = re.compile(rf"(?m)^{re.escape(STATUS)} .+? · ")
RETIRED_TABLE = (
    "## Retired",
    "",
    "Companies that left the watchlist. Their pages and records are kept.",
    "",
    "| Company | Retired | Why |",
    "| --- | --- | --- |",
)
COVERAGE = "## Coverage"
# how a page's relative links start before and after its move into retired/: files beside the
# companies/ folder, pages in retired/, and pages in companies/
DOWN = {"../": "](../../", "retired/": "](", "": "](../"}
UP = {"../../": "](../", "": "](retired/", "../": "]("}


@dataclass(frozen=True, slots=True)
class Closing:
    """What the store remembers of a company that left."""

    rule: str
    view: str
    score: str


type Remember = Callable[[str], Closing]


def file_pages(workspace: Workspace, watchlist: Watchlist, remember: Remember) -> list[str]:
    """Move each page that is out of place; return a line for each.

    A company's new texts are worked out before any file is touched, so a refusal leaves its page
    where the next run finds it.
    """
    moved: list[str] = []
    for company in watchlist.retired:
        page = workspace.page(company.slug)
        if page.exists():
            text = shelved_links(closed(_read(page), company, remember(company.slug)))
            readme = readme_retires(_read(workspace.readme), company)
            _move(workspace, company.slug, text, retired=True)
            _write(workspace.readme, readme)
            moved.append(f"{company.slug} retired: {workspace.page(company.slug, retired=True)}")
    for company in watchlist.companies:
        page = workspace.page(company.slug, retired=True)
        if page.exists():
            readme = readme_reinstates(_read(workspace.readme), company)
            _move(workspace, company.slug, listed_links(_read(page)), retired=False)
            _write(workspace.readme, readme)
            moved.append(f"{company.slug} is back: {workspace.page(company.slug)}")
    return moved


def remembered(store: Store, slug: str) -> Closing:
    """Read the rule it left by, its last view and its last logged score."""
    rule = store.query(
        "SELECT rule FROM selection_log WHERE slug = ? AND change = 'retired' "
        "ORDER BY date DESC LIMIT 1",
        [slug],
    )
    view = store.query(
        "SELECT change, date FROM raw_reviews WHERE slug = ? AND list_contains(?, change) "
        "ORDER BY date DESC LIMIT 1",
        [slug, list(MOVES_THE_VIEW)],
    )
    score = store.query(
        "SELECT score, verdict, as_of FROM score_log WHERE slug = ? ORDER BY as_of DESC LIMIT 1",
        [slug],
    )
    return Closing(
        rule=text(rule[0], "rule") if rule else "not logged",
        view=f"{view[0]['change']} since {view[0]['date']}" if view else "open",
        score=_score(score[0]) if score else "none logged",
    )


def _score(row: Fields) -> str:
    score = optional_number(row, "score")
    points = "" if score is None else f"{score:.0f} of 100, "
    return f"{points}{row['verdict']} ({row['as_of']})"


# ---------------------------------------------------------------- the page's text


def closed(page: str, company: RetiredCompany, closing: Closing) -> str:
    """Add the closing section at the page's end and set its status."""
    section = (
        f"{RETIRED_HEADING}{company.retired_on}\n\n"
        f"- **Why:** {company.reason}\n"
        f"- **Rule:** {closing.rule.replace('_', ' ')}\n"
        f"- **Last view:** {closing.view}\n"
        f"- **Last decision score:** {closing.score}\n\n"
        "The page is kept as it stood; rounds no longer update it.\n"
    )
    status = f"{STATUS} Retired {company.retired_on} · "
    return f"{STATUS_LINE.sub(status, page, count=1).rstrip()}\n\n{section}"


def shelved_links(page: str) -> str:
    """Rewrite a page's relative links for its move into retired/, one folder down."""
    return re.sub(r"\]\((\.\./|retired/|(?=[\w-]+\.md\)))", lambda m: DOWN[m[1]], page)


def listed_links(page: str) -> str:
    """Undo `shelved_links`, for a page that comes back."""
    return re.sub(r"\]\((\.\./\.\./|\.\./|(?=[\w-]+\.md\)))", lambda m: UP[m[1]], page)


def _move(workspace: Workspace, slug: str, text: str, *, retired: bool) -> None:
    """Move a company's page, with its new text, its event notes and the links to it."""
    old, new = (workspace.page(slug, retired=place) for place in (not retired, retired))
    if new.exists():
        msg = f"{new} exists already: look at both pages and keep one"
        raise FileExistsError(msg)
    new.parent.mkdir(exist_ok=True)
    _write(new, text)
    old.unlink()
    _relink(workspace, slug, retired=retired)
    notes_old, notes_new = (
        workspace.event_note(slug, retired=place) for place in (not retired, retired)
    )
    if notes_old.exists():
        notes_new.parent.mkdir(exist_ok=True)
        notes_old.rename(notes_new)


def _relink(workspace: Workspace, slug: str, *, retired: bool) -> None:
    """Point the other pages' links at the page's new place."""
    name = f"{slug}.md"
    listed, shelved = (workspace.page(slug, retired=place).parent for place in (False, True))
    for folder, active_link, retired_link in (
        (listed, name, f"{RETIRED}/{name}"),
        (shelved, f"../{name}", name),
    ):
        before, after = (active_link, retired_link) if retired else (retired_link, active_link)
        for page in folder.glob("*.md"):
            text = _read(page)
            if page.name != name and f"]({before})" in text:
                _write(page, text.replace(f"]({before})", f"]({after})"))


# ---------------------------------------------------------------- the workspace README


def readme_retires(text: str, company: RetiredCompany) -> str:
    """Move the company from the coverage table to the Retired table; its links follow."""
    active, shelved = _readme_links(company.slug)
    rows = [line for line in text.splitlines() if not _is_row(line, active)]
    row = f"| [{company.name}]({shelved}) | {company.retired_on} | {company.reason} |"
    if RETIRED_TABLE[0] in rows:
        end = _table_end(rows, rows.index(RETIRED_TABLE[0]))
        rows.insert(end, row)
    else:
        end = _table_end(rows, rows.index(COVERAGE))
        rows[end:end] = ["", *RETIRED_TABLE, row]
    return "\n".join(rows).replace(f"]({active})", f"]({shelved})") + "\n"


def readme_reinstates(text: str, company: Company) -> str:
    active, shelved = _readme_links(company.slug)
    rows = [line for line in text.splitlines() if not _is_row(line, shelved)]
    cells = (
        f"[{company.name}]({active})",
        company.listing.ticker,
        company.group,
        "Back on the list",
    )
    row = f"| {' | '.join(cells)} |"
    rows.insert(_table_end(rows, rows.index(COVERAGE)), row)
    return "\n".join(rows).replace(f"]({shelved})", f"]({active})") + "\n"


def _readme_links(slug: str) -> tuple[str, str]:
    return f"companies/{slug}.md", f"companies/{RETIRED}/{slug}.md"


def _is_row(line: str, link: str) -> bool:
    """Tell a company's row in the Coverage or Retired table: four or three cells, link first."""
    cells = line.strip().strip("|").split(" | ")
    first = re.fullmatch(rf"\[[^\]]+\]\({re.escape(link)}\)", cells[0].strip())
    return line.startswith("| [") and first is not None and len(cells) in {3, 4}


def _table_end(rows: Sequence[str], heading: int) -> int:
    """Return the index after the last row of the first table below a heading."""
    start = next(i for i in range(heading, len(rows)) if rows[i].startswith("|"))
    return next((i for i in range(start, len(rows)) if not rows[i].startswith("|")), len(rows))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
