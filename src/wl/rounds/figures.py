"""Find the figures and the links in a page's text, as the page writes them."""

from __future__ import annotations

import re
from dataclasses import dataclass

from wl.rounds.page_format import LINK

MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec"
)
CURRENCIES = "USD|EUR|DKK|NOK|SEK|CHF|GBP|CAD|JPY|AUD|HKD|CNY|ISK|PLN"
UNITS = (
    "patients?|participants?|subjects?|shares?|analysts?|employees?|jobs?|stores?|"
    "restaurants?|locations?|plants?|sites?|vessels?|ships?|satellites?|vehicles?|units?|"
    "customers?|orders?|contracts?|sessions?|trading days?|days?|weeks?|months?|years?|"
    "points?|pp|bps?|basis points?|times|MWh|GWh|TWh|kWh|MW|GW|tonnes?|tons?|oz|ounces?|"
    "lbs?|barrels?|boe|TEU|km|letters?"
)
NUMBER = r"\d(?:[\d,]*\d)?(?:\.\d+)?"
RANGE = rf"{NUMBER}(?:\s?[–-]\s?{NUMBER})?"  # noqa: RUF001 (an en dash joins a range)
SCALE = r"\s?(?:m|bn|k|million|billion|trillion|thousand)\b"
SIGN = r"[+\-−]?"  # noqa: RUF001 (the pages write a minus sign)
CURRENCY = rf"(?:[$€£¥]\s?|\b(?:{CURRENCIES})\s)"
FIGURE = re.compile(
    "|".join(
        (
            r"\b\d{4}-\d{2}-\d{2}\b",  # an ISO date
            rf"{SIGN}{CURRENCY}{RANGE}(?:{SCALE})?(?:/[a-z]+\b)?",  # an amount
            rf"{SIGN}{RANGE}\s?(?:%|per ?cent\b|percent\b)",  # a percentage
            rf"\b\d{{1,2}}(?:\s?[–-]\s?\d{{1,2}})?\s(?:{MONTHS})\b(?:\s\d{{4}}\b)?",  # noqa: RUF001
            rf"\b(?:{MONTHS})\s\d{{1,2}}\b(?:,\s\d{{4}})?",  # Dec 14, 2026
            rf"\b(?:{MONTHS})\s\d{{4}}\b",  # December 2026
            r"\b(?:Q[1-4]|H[12]|9M|FY|fiscal)\s?\d{4}\b",  # a reporting period
            r"\b(?:(?:first|second|third|fourth) quarter|(?:first|second) half) of \d{4}\b",
            rf"{SIGN}{RANGE}{SCALE}",  # a scaled count, 1.05m
            rf"{RANGE}(?:x\b|\s(?:{UNITS})\b)",  # a number with a unit
        )
    )
)
ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
AMOUNT = re.compile(rf"{CURRENCY}(?P<number>{NUMBER})")


@dataclass(frozen=True, slots=True)
class Figure:
    value: float
    decimals: int

    def agrees(self, value: float) -> bool:
        """Tell whether a value rounds to this figure as written."""
        return abs(value - self.value) <= 0.5 * 10**-self.decimals + 1e-9


def links_in(text: str) -> tuple[str, ...]:
    """Return the web links of a markdown text, each once, in order."""
    urls = (url for _, url in LINK.findall(text) if url.startswith(("http://", "https://")))
    return tuple(dict.fromkeys(urls))


def figures_in(text: str) -> tuple[str, ...]:
    """Return the figures of a text as written, each once; a link is no figure."""
    plain = LINK.sub("", text).replace("**", "")
    return tuple(dict.fromkeys(found.group(0).strip() for found in FIGURE.finditer(plain)))


def amounts_in(text: str) -> list[Figure]:
    return [figure_of(found.group("number")) for found in AMOUNT.finditer(text)]


def figure_of(written: str) -> Figure:
    number = written.replace(",", "")
    decimals = len(number.partition(".")[2])
    return Figure(float(number), decimals)
