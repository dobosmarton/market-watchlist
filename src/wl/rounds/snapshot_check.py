"""Check a page's snapshot close and its change against the store's closes."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date
from typing import TYPE_CHECKING

from wl.rounds.claims import STORE_NAME, Claim, StoreVerdict
from wl.rounds.figures import AMOUNT, ISO_DATE, amounts_in, figure_of
from wl.rounds.page_format import LINK, PRICE

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from wl.rounds.figures import Figure

BOLD = re.compile(r"\*\*(.+?)\*\*")
PERCENT = re.compile(
    r"(?:\b(?P<word>up|rose|gained|down|fell|lost)\s+)?(?P<sign>[+\-−])?"  # noqa: RUF001
    r"(?P<number>\d+(?:\.\d+)?)\s?%"
)
FALLING = ("down", "fell", "lost", "-", "−")  # noqa: RUF001


def with_snapshot_check(
    claims: Sequence[Claim], closes: Mapping[date, float], previous: date | None
) -> list[Claim]:
    """Give the page's snapshot close (the first price claim that cites the store) its verdict."""
    target = next((claim for claim in claims if _is_close_claim(claim)), None)
    if target is None:
        return list(claims)
    verdict = price_check(target.text, closes, previous)
    return [replace(claim, store=verdict) if claim is target else claim for claim in claims]


def _is_close_claim(claim: Claim) -> bool:
    text = LINK.sub("", claim.text)
    return (
        claim.part == PRICE
        and STORE_NAME in text
        and "close" in text.lower()
        and ISO_DATE.search(text) is not None
        and AMOUNT.search(text) is not None
    )


def price_check(text: str, closes: Mapping[date, float], previous: date | None) -> StoreVerdict:
    """Check a snapshot claim against the store's closes.

    The close must be the store's close on the claim's first date, and the change and the
    base close those since the last close before the previous review.
    """
    plain = LINK.sub("", text)
    when = date.fromisoformat(ISO_DATE.findall(plain)[0])
    close = closes.get(when)
    if close is None:
        return StoreVerdict("differs", f"the store has no close on {when}")
    found = f"store close {close:,.2f} on {when}"
    written = _page_close(plain)
    base_day = base_close_day(closes, previous)
    if base_day is None:
        return StoreVerdict("confirmed" if written.agrees(close) else "differs", found)
    base = closes[base_day]
    change = (close / base - 1) * 100
    found += f", {change:+.1f}% from {base:,.2f} on {base_day}"
    agrees = (
        written.agrees(close)
        and any(figure.agrees(base) for figure in amounts_in(plain))
        and any(_percent_agrees(percent, change) for percent in PERCENT.finditer(plain))
    )
    return StoreVerdict("confirmed" if agrees else "differs", found)


def base_close_day(closes: Mapping[date, float], previous: date | None) -> date | None:
    """Return the day of the last close before the previous review, if the store has one."""
    before = [day for day in closes if previous is not None and day < previous]
    return max(before) if before else None


def _page_close(plain: str) -> Figure:
    """Read the close as the page writes it: the first bold amount, else the first amount."""
    bold = [figure for chunk in BOLD.findall(plain) for figure in amounts_in(chunk)]
    return (bold or amounts_in(plain))[0]


def _percent_agrees(found: re.Match[str], change: float) -> bool:
    figure = figure_of(found.group("number"))
    direction = found.group("sign") or found.group("word")
    if direction is None:
        return figure.agrees(abs(change))
    return figure.agrees(-change if direction in FALLING else change)
