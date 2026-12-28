"""Read a page's newest research update and turn its bullets into claims to verify.

A claim is one bullet of Reported evidence, News since last update or Price and market snapshot
that carries a figure (an amount, a percentage, a number with a unit, a date). The interpretation
is inference and the next checks are plans, so neither gives claims. A claim's sources are its
links; a Reported evidence bullet without one rests on the update's Primary source. Its class is
the weakest of its links, ``unsourced`` when it has none, and ``store`` for a price bullet that
cites only watchlist-data. Figures the web cannot check are judged here as skipped: every figure
of a ``store`` claim, and those written only before a "(watchlist-data" citation in a sentence or
clause that has no link.

A claim is sampled for the verifiers when the company is held, or the round's review moved the
view or judged a check (then every claim with a figure the web can check), when it is an unsourced
claim of Reported evidence or News, and otherwise for ``SAMPLE_SIZE`` claims per page, Reported
evidence first, drawn with a seed of slug and round date so a rerun draws the same ones.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, replace
from datetime import date
from typing import TYPE_CHECKING, Literal

from wl.rounds.figures import figures_in, links_in
from wl.rounds.page_format import NEWS, PRICE, REPORTED, UPDATE_PARTS
from wl.rounds.source_classes import classify, weakest

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wl.rounds.source_classes import SourceClass, SourceRules

type ClaimClass = SourceClass | Literal["unsourced", "store"]

CLAIM_PARTS = (REPORTED, NEWS, PRICE)
FALLBACK_PARTS = (REPORTED,)  # a reported figure without a link rests on the primary source
UNSOURCED_PARTS = (REPORTED, NEWS)  # a claim there without a link is always sampled
SAMPLE_SIZE = 5
STORE_NAME = "watchlist-data"  # what the pages call this project's store when they cite it
UNSOURCED: ClaimClass = "unsourced"
STORE: ClaimClass = "store"

UPDATE_HEADING = re.compile(r"^## Research update(?::| —) (\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)
NEXT_HEADING = re.compile(r"^## ", re.MULTILINE)
PART_LABEL = re.compile(
    r"^\*\*(" + "|".join(re.escape(p) for p in UPDATE_PARTS) + r")\*\*\s*$", re.MULTILINE
)
PRIMARY = re.compile(r"\*\*Primary source:\*\*(.*)", re.DOTALL)
SENTENCE_START = re.compile(r"\s+[A-Z(\[*]")  # what follows a full stop that ends a sentence
STORE_CITED = f"({STORE_NAME}"  # a clause's source in brackets: "(watchlist-data ...)"
BULLET = re.compile(r"^(?P<indent>\s*)[-*] (?P<text>.*)$")


@dataclass(frozen=True, slots=True)
class Bullet:
    part: str
    text: str
    links: tuple[str, ...]  # its own web links, or its parent bullet's when it has none


@dataclass(frozen=True, slots=True)
class Update:
    day: date
    company: str
    previous: date | None  # the date of the update before it
    primary: tuple[str, ...]  # the Primary source links
    bullets: tuple[Bullet, ...]


@dataclass(frozen=True, slots=True)
class StoreVerdict:
    verdict: Literal["confirmed", "differs"]
    found: str


@dataclass(frozen=True, slots=True)
class Claim:
    id: str
    part: str
    text: str
    figures: tuple[str, ...]
    urls: tuple[str, ...]
    source_class: ClaimClass
    sample: bool = False
    store: StoreVerdict | None = None
    skipped: tuple[str, ...] = ()  # figures only the store gives, judged here


# ---------------------------------------------------------------- parsing
def newest_update(text: str) -> Update | None:
    """Read the page's newest research update, or None when it has none."""
    headings = list(UPDATE_HEADING.finditer(text))
    if not headings:
        return None
    newest = headings[0]
    following = NEXT_HEADING.search(text, newest.end())
    body = text[newest.end() : following.start() if following else len(text)]
    pieces = PART_LABEL.split(body)  # [period line, label, text, label, text, ...]
    primary = PRIMARY.search(pieces[0])
    return Update(
        day=date.fromisoformat(newest.group(1)),
        company=text.splitlines()[0].removeprefix("# ").strip(),
        previous=date.fromisoformat(headings[1].group(1)) if len(headings) > 1 else None,
        primary=links_in(primary.group(1)) if primary else (),
        bullets=tuple(
            bullet
            for label, chunk in zip(pieces[1::2], pieces[2::2], strict=True)
            if label in CLAIM_PARTS
            for bullet in bullets_of(label, chunk)
        ),
    )


def bullets_of(part: str, body: str) -> list[Bullet]:
    """Split a part into bullets; a nested bullet without links takes its parent's."""
    lines: list[tuple[int, str]] = []  # each bullet's indent and text
    joins = False  # whether a plain line continues the item above it
    for line in body.splitlines():
        found = BULLET.match(line)
        if found:
            lines.append((len(found.group("indent")), found.group("text").strip()))
        elif line.strip() and joins:
            indent, text = lines[-1]
            lines[-1] = (indent, f"{text} {line.strip()}")
        elif line.strip():
            lines.append((0, line.strip()))  # a paragraph counts as one bullet
        joins = bool(line.strip())
    bullets: list[Bullet] = []
    parent: tuple[str, ...] = ()
    for indent, text in lines:
        own = links_in(text)
        if not indent:
            parent = own
        bullets.append(Bullet(part, text, own or (parent if indent else ())))
    return bullets


# ---------------------------------------------------------------- claims
def claims_of(slug: str, update: Update, rules: SourceRules) -> list[Claim]:
    """Turn each bullet that carries a figure into a claim with its sources, in page order."""
    claims: list[Claim] = []
    for bullet in update.bullets:
        figures = figures_in(bullet.text)
        if not figures:
            continue
        urls = bullet.links or (update.primary if bullet.part in FALLBACK_PARTS else ())
        source_class = _claim_class(bullet, urls, rules)
        claims.append(
            Claim(
                id=f"{slug}-{len(claims) + 1}",
                part=bullet.part,
                text=bullet.text,
                figures=figures,
                urls=urls,
                source_class=source_class,
                skipped=figures if source_class == STORE else store_figures(bullet.text),
            )
        )
    return claims


def store_figures(text: str) -> tuple[str, ...]:
    """Return the figures written only before "(watchlist-data" in a clause without a link."""
    heads: list[str] = []  # the text each store citation covers
    rest: list[str] = []  # all other text
    for clause in clauses_of(text):
        head, cited, tail = clause.partition(STORE_CITED)
        if cited and not links_in(clause):
            heads.append(head)
            rest.append(tail)
        else:
            rest.append(clause)
    elsewhere = {figure for part in rest for figure in figures_in(part)}
    found = (figure for head in heads for figure in figures_in(head) if figure not in elsewhere)
    return tuple(dict.fromkeys(found))


def clauses_of(text: str) -> list[str]:
    """Split a text into sentences and semicolon clauses, never inside brackets."""
    clauses: list[str] = []
    depth = start = 0  # how many brackets are open, and where the clause began
    for index, char in enumerate(text):
        depth = max(0, depth + (char in "([") - (char in ")]"))
        if depth == 0 and _ends_clause(text, index):
            clauses.append(text[start : index + 1].strip())
            start = index + 1
    return [*clauses, text[start:].strip()]


def _ends_clause(text: str, index: int) -> bool:
    char = text[index]
    if char == ";":
        return True
    return char in ".!?" and SENTENCE_START.match(text, index + 1) is not None


def _claim_class(bullet: Bullet, urls: tuple[str, ...], rules: SourceRules) -> ClaimClass:
    if urls:
        return weakest(classify(url, rules) for url in urls)
    return STORE if bullet.part == PRICE and STORE_NAME in bullet.text else UNSOURCED


def sampled(
    claims: Sequence[Claim], slug: str, round_date: date, *, sample_all: bool
) -> list[Claim]:
    """Mark the claims the verifiers check; the seeded draw is the same on every run."""
    open_claims = [claim for claim in claims if _checkable(claim)]
    if sample_all:
        chosen = {claim.id for claim in open_claims}
    else:
        always = [
            c for c in open_claims if c.source_class == UNSOURCED and c.part in UNSOURCED_PARTS
        ]
        pool = [claim for claim in open_claims if claim not in always]
        draw = random.Random(f"{slug}{round_date.isoformat()}")  # noqa: S311  (a sample, not a secret)
        reported = [claim for claim in pool if claim.part == REPORTED]
        rest = [claim for claim in pool if claim.part != REPORTED]
        ordered = draw.sample(reported, len(reported)) + draw.sample(rest, len(rest))
        chosen = {claim.id for claim in [*always, *ordered[:SAMPLE_SIZE]]}
    return [replace(claim, sample=claim.id in chosen) for claim in claims]


def _checkable(claim: Claim) -> bool:
    """Tell whether a web verifier can check it: no store verdict, a figure not skipped."""
    return claim.store is None and any(f not in claim.skipped for f in claim.figures)
