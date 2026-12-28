"""Rows the dashboard takes from the company pages: their update, evidence log and metrics."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wl.rounds.page_format import (
    BUSINESS,
    FACT_SEPARATOR,
    INTERPRETATION,
    KEY_FACTS,
    LINK,
    LOG,
    METRICS,
    NEWS,
    NEXT,
    PRICE,
    REPORTED,
    RISKS,
    SIGNALS,
    STATUS,
    THESIS,
    UPDATE,
)
from wl.rounds.pages import MOVES_THE_VIEW

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.dashboard.sources import Sources
    from wl.store import Row

UPDATE_FIELDS = {
    REPORTED: "reported", NEWS: "news", PRICE: "price_note", INTERPRETATION: "interpretation",
    NEXT: "next",
}  # fmt: skip
PART = re.compile(
    rf"^\*\*({'|'.join(re.escape(part) for part in UPDATE_FIELDS)})\*\*\s*$", re.MULTILINE
)
HEADER = re.compile(rf"{re.escape(STATUS)} (.+?) · \*\*As of:\*\* .+? · \*\*Theme:\*\* (.+)")
NEWEST_UPDATE = re.compile(
    rf"^{re.escape(UPDATE)}(\d{{4}}-\d{{2}}-\d{{2}})\s*$(.*?)(?=^## )", re.MULTILINE | re.DOTALL
)
SCOPE_ONLY = "scope only"  # the first round's log rows without a review of their own
METRIC_CELLS = 6
METRIC_HEADINGS = ("Period end", "---")


@dataclass(frozen=True, slots=True)
class Page:
    slug: str
    text: str
    company: str
    status: str
    theme: str


def research_log(sources: Sources) -> list[Row]:
    """Give each page's evidence log, one row per round with a review in the research notes."""
    return [row for page in _pages(sources) for row in _log_rows(page, sources)]


def companies(sources: Sources) -> list[Row]:
    """Give each company's summary and latest research update, its parts kept as markdown."""
    return [_summary(page, sources) for page in _pages(sources)]


def metrics(sources: Sources) -> list[Row]:
    """Give the pages' metric histories: one reported figure per row, newest last."""
    return [row for page in _pages(sources) for row in _metric_rows(page)]


# ---------------------------------------------------------------- one page
def _pages(sources: Sources) -> list[Page]:
    return [_read(path, sources) for path in sorted(sources.workspace.companies.glob("*.md"))]


def _read(path: Path, sources: Sources) -> Page:
    text = path.read_text(encoding="utf-8")
    found = HEADER.search(text)
    status, theme = (found.group(1), found.group(2).strip()) if found else ("", "")
    return Page(path.stem, text, sources.names[path.stem], status, theme)


def _log_rows(page: Page, sources: Sources) -> list[Row]:
    rows: list[Row] = []
    standing: object = "open"  # our view after the round
    for seq, cells in enumerate(table_rows(section(page.text, LOG), "20")):
        when, evidence, source, effect = cells
        review = sources.reviews.get((page.slug, when))
        if review is None or effect.lower().startswith(SCOPE_ONLY):
            continue
        standing = review["change"] if review["change"] in MOVES_THE_VIEW else standing
        rows.append({
            "slug": page.slug, "company": page.company, "theme": page.theme,
            "status_now": page.status, "date": when, "seq": seq, "change": review["change"],
            "standing": standing, "grounds": review["grounds"], "evidence": plain(evidence),
            "effect": plain(effect), **_source(source),
        })  # fmt: skip
    return rows


def _summary(page: Page, sources: Sources) -> Row:
    business = section(page.text, BUSINESS).split(THESIS)[0]
    intro, _, facts = business.partition(KEY_FACTS)
    updated, period_line, parts = _newest_update(page)
    note = sources.research[page.slug]
    view_since = str(note["view_since"]) if note["view_since"] else None
    view_note = sources.review(page.slug, view_since)["note"] if view_since else None
    return {
        "slug": page.slug, "company": page.company, "theme": page.theme,
        "status_now": page.status, "business": plain(intro), "facts": key_facts(facts),
        "signals": plain(section(page.text, SIGNALS)), "risks": plain(section(page.text, RISKS)),
        "thesis": note["thesis"], "view": note["view"], "view_since": view_since,
        "view_note": view_note, "view_grounds": note["view_grounds"],
        "last_review": str(note["last_review"]), "last_change": note["last_change"],
        "last_note": note["last_note"],
        "last_period": sources.review(page.slug, updated)["period"],
        "open_checks": note["open_checks"], "next_check_due": note["next_check_due"],
        "update_date": updated, "period_line": period_line, **parts,
    }  # fmt: skip


def _newest_update(page: Page) -> tuple[str, str, dict[str, str]]:
    """Return the newest update's date, its opening line and its parts by the page's field."""
    found = NEWEST_UPDATE.search(page.text)
    if found is None:
        msg = f"{page.slug}: no research update"
        raise ValueError(msg)
    period_line, *pieces = PART.split(found.group(2))  # then label, text, label, text, ...
    parts = {
        UPDATE_FIELDS[label]: body.strip()
        for label, body in zip(pieces[::2], pieces[1::2], strict=True)
    }
    if missing := set(UPDATE_FIELDS.values()) - set(parts):
        msg = f"{page.slug}: the update lacks {', '.join(sorted(missing))}"
        raise ValueError(msg)
    return found.group(1), period_line.strip(), parts


def _metric_rows(page: Page) -> list[Row]:
    return [
        {
            "key": f"{page.slug}|{seq}", "slug": page.slug, "seq": seq, "period": plain(cells[0]),
            "metric": plain(cells[1]), "value": plain(cells[2]), "unit": plain(cells[3]),
            **_source(cells[4]), "note": plain(cells[5]),
        }
        for seq, cells in enumerate(table_rows(section(page.text, METRICS), ""))
        if len(cells) == METRIC_CELLS and not _is_heading(cells[0])
    ]  # fmt: skip


def _is_heading(cell: str) -> bool:
    return cell in METRIC_HEADINGS or set(cell) <= {"-", ":"}


def _source(cell: str) -> Row:
    link = LINK.search(cell)
    return {
        "source_title": link.group(1) if link else plain(cell),
        "source_url": link.group(2) if link else None,
    }


# ---------------------------------------------------------------- markdown
def plain(markdown: str) -> str:
    """Turn markdown into plain text: links keep their words, bold markers go."""
    return LINK.sub(r"\1", markdown).replace("**", "").strip()


def section(text: str, heading: str) -> str:
    """Return the body under a heading of any level, up to the next heading."""
    found = re.search(
        rf"^#+ {re.escape(heading)}\s*$(.*?)(?=^#+ |\Z)", text, re.MULTILINE | re.DOTALL
    )
    return found.group(1).strip() if found else ""


def table_rows(body: str, first: str) -> list[list[str]]:
    """Return the cells of a table's rows; `first` is how a wanted row's first cell starts."""
    return [
        [cell.strip() for cell in line.strip().strip("|").split(" | ")]
        for line in body.splitlines()
        if line.startswith(f"| {first}")
    ]


def key_facts(line: str) -> list[list[str]]:
    """Return the key-facts line as [label, value] pairs, in the page's order."""
    facts = (fact.partition(": ") for fact in line.strip().split(FACT_SEPARATOR) if fact)
    return [[label.strip(), value.strip()] for label, _, value in facts]
