"""Give each company page a plain introduction and a key-facts line, and check they are there.

The introductions come from writer agents, one JSON file per company (``IntroFile``). Applying
them writes the introduction and the key-facts line between the page's "Business and market
question" heading and its thesis; the rest of the page stays byte for byte. The listing comes
from the watchlist and the revenue from the latest fiscal year in ``marts.fin_annual``, never
from the JSON, so applying the same files again after the annual reports renews the revenue.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from wl.rounds.page_format import (
    BUSINESS,
    EM_DASH,
    FACT_SEPARATOR,
    FILLER,
    KEY_FACTS,
    THESIS,
)
from wl.rounds.values import BILLION, MILLION, day, optional_number, optional_text, text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import date
    from pathlib import Path

    from wl.config import Watchlist
    from wl.rounds.workspace import Workspace
    from wl.store import Store

HEADING = f"## {BUSINESS}"
LABELS = ("Headquarters", "Founded", "Employees", "Listed", "Revenue")
NOT_REPORTED = "not reported"
WORDS = range(60, 121)
SENTENCES = range(3, 6)
WHOLE_FROM = 100  # 247bn, not 247.3bn
SECTION = re.compile(
    rf"^{re.escape(HEADING)}\n(.*?)^(?={re.escape(THESIS)})", re.MULTILINE | re.DOTALL
)
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
EXCHANGES = {
    "XAMS": "Euronext Amsterdam", "XASE": "NYSE American", "XCSE": "Nasdaq Copenhagen",
    "XETR": "Xetra (Frankfurt)", "XNAS": "Nasdaq", "XNGS": "Nasdaq", "XNYS": "NYSE",
    "XOSL": "Oslo Børs",
}  # fmt: skip


class IntroFile(BaseModel):
    """One company's introduction and facts, as a writer agent leaves them."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    slug: str
    intro: str
    headquarters: str | None = None
    founded: str | None = None
    employees: int | None = None
    employees_year: int | None = None
    # a few words when the count is worked out, not reported (`without Euro Co`)
    employees_note: str | None = None


@dataclass(frozen=True, slots=True)
class Revenue:
    """A company's revenue for its latest fiscal year in the store (None before any sales)."""

    amount: float | None
    ccy: str
    period_end: date


@dataclass(frozen=True, slots=True)
class Listed:
    mic: str
    ticker: str


def about(count: int) -> str:
    """Round a headcount to about three significant figures, with thousands separators."""
    digits = len(str(abs(count)))
    return f"{round(count, -max(digits - 3, 0)):,}"


def employees_text(count: int | None, year: int | None, note: str | None = None) -> str:
    if count is None:
        return NOT_REPORTED
    when = ", ".join(str(part) for part in (year, note) if part)
    return f"about {about(count)}" + (f" ({when})" if when else "")


def amount_text(amount: float) -> str:
    """`3.1bn`, `247bn`, `412m`, `1.2m`, `0.45m`; a half rounds up, as the reports round it."""
    scale, unit = (BILLION, "bn") if abs(amount) >= BILLION else (MILLION, "m")
    value = Decimal(str(amount)) / Decimal(scale)
    decimals = 0 if abs(value) >= WHOLE_FROM else 1 if abs(value) >= 1 else 2
    return f"{value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)}{unit}"


def revenue_text(revenue: Revenue | None) -> str:
    if revenue is None:
        return NOT_REPORTED
    year = f"(year to {revenue.period_end:%b %Y})"
    if not revenue.amount:
        return f"none yet {year}"
    return f"{revenue.ccy} {amount_text(revenue.amount)} {year}"


def listed_text(listed: Listed) -> str:
    return f"{EXCHANGES.get(listed.mic, listed.mic)} ({listed.ticker})"


def facts_line(intro: IntroFile, listed: Listed, revenue: Revenue | None) -> str:
    values = (
        intro.headquarters or NOT_REPORTED,
        intro.founded or NOT_REPORTED,
        employees_text(intro.employees, intro.employees_year, intro.employees_note),
        listed_text(listed),
        revenue_text(revenue),
    )
    return f"{KEY_FACTS} " + FACT_SEPARATOR.join(
        f"{label}: {value}" for label, value in zip(LABELS, values, strict=True)
    )


def with_intro(page: str, intro: str, facts: str) -> str:
    """Replace the page's introduction and key-facts line; nothing else changes."""
    found = list(SECTION.finditer(page))
    if len(found) != 1:
        msg = f"expected one '{HEADING}' section ending at '{THESIS}', found {len(found)}"
        raise ValueError(msg)
    start, end = found[0].span(1)
    return f"{page[:start]}\n{intro.strip()}\n\n{facts}\n\n{page[end:]}"


def problems(page: str) -> list[str]:
    """List what keeps a page's introduction from passing; empty when it passes."""
    found = SECTION.search(page)
    if found is None:
        return [f"no '{HEADING}' section ending at '{THESIS}'"]
    intro, _, facts = found.group(1).partition(KEY_FACTS)
    intro = intro.strip()
    if not facts:
        return ["no key-facts line"]
    issues: list[str] = []
    words, sentences = len(intro.split()), len(SENTENCE_END.findall(intro))
    if words not in WORDS:
        issues.append(f"{words} words")
    if sentences not in SENTENCES:
        issues.append(f"{sentences} sentences")
    labels = re.findall(r"(?:^|· )([A-Za-z]+): ", facts.strip())
    if tuple(labels) != LABELS:
        issues.append(f"facts labels {labels}")
    if EM_DASH in found.group(1):
        issues.append("em dash")
    issues.extend(f"banned word: {word}" for word in FILLER.findall(intro))
    return issues


def apply(
    workspace: Workspace,
    intros: Path,
    listings: Mapping[str, Listed],
    revenues: Mapping[str, Revenue],
) -> list[str]:
    """Write each introduction into its page, or none when one does not fit; return the slugs."""
    files = [
        IntroFile.model_validate_json(path.read_bytes()) for path in sorted(intros.glob("*.json"))
    ]
    if unlisted := [intro.slug for intro in files if intro.slug not in listings]:
        msg = f"not on the watchlist: {', '.join(unlisted)}"
        raise ValueError(msg)
    pages: dict[str, str] = {}
    for intro in files:
        facts = facts_line(intro, listings[intro.slug], revenues.get(intro.slug))
        page = workspace.page(intro.slug).read_text(encoding="utf-8")
        try:
            pages[intro.slug] = with_intro(page, intro.intro, facts)
        except ValueError as error:
            msg = f"{intro.slug}: {error}"
            raise ValueError(msg) from error
    for slug, page in pages.items():
        workspace.page(slug).write_text(page, encoding="utf-8")
    return list(pages)


def problems_by_page(workspace: Workspace) -> dict[str, list[str]]:
    """Return what keeps each page's introduction from passing, empty where it passes."""
    return {
        page.stem: problems(page.read_text(encoding="utf-8"))
        for page in sorted(workspace.companies.glob("*.md"))
    }


def report(found: Mapping[str, Sequence[str]]) -> list[str]:
    """Return a line per page, then the failing pages' names."""
    lines = [f"{slug:9} {'; '.join(issues) or 'ok'}" for slug, issues in found.items()]
    failed = [slug for slug, issues in found.items() if issues]
    return [*lines, f"failed: {', '.join(failed)}"] if failed else lines


# ---------------------------------------------------------------- the owner's list and store
def listings_of(watchlist: Watchlist) -> dict[str, Listed]:
    return {c.slug: Listed(c.listing.mic, c.listing.ticker) for c in watchlist.companies}


def revenues_of(store: Store, watchlist: Watchlist) -> dict[str, Revenue]:
    """Read each company's revenue for its latest fiscal year."""
    reporting = {c.slug: c.reporting_ccy for c in watchlist.companies}
    rows = store.query(
        "SELECT slug, period_end, revenue, ccy FROM marts.fin_annual "
        "QUALIFY row_number() OVER (PARTITION BY slug ORDER BY period_end DESC) = 1"
    )
    return {
        (slug := text(r, "slug")): Revenue(
            amount=optional_number(r, "revenue"),
            ccy=optional_text(r, "ccy") or reporting.get(slug, ""),
            period_end=day(r, "period_end"),
        )
        for r in rows
    }
