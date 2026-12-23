"""The watchlist: which companies we track and where each one's data comes from."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from pathlib import Path

type PriceSource = Literal["twelvedata", "yahoo", "euronext"]
type FinancialsSource = Literal["sec", "esef", "manual"]
# what kind of company it is, as marts.profile screens it from its own figures
type Strategy = Literal["established", "emerging", "pre_revenue"]

# Markets whose prices the Euronext download covers.
EURONEXT_MICS = frozenset({"XAMS", "XBRU", "XDUB", "XLIS", "XMSM", "XMIL", "XOSL", "XPAR"})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Listing(_Frozen):
    mic: str = Field(pattern=r"^[A-Z]{4}$")
    ticker: str
    ccy: str = Field(pattern=r"^[A-Z]{3}$")
    yahoo: str


class Sources(_Frozen):
    prices: PriceSource
    financials: FinancialsSource


class Company(_Frozen):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    group: str
    isin: str | None = Field(default=None, pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    lei: str | None = Field(default=None, pattern=r"^[A-Z0-9]{18}[0-9]{2}$")
    cik: int | None = None
    fiscal_year_end_month: int = Field(default=12, ge=1, le=12)
    listing: Listing
    reporting_ccy: str = Field(pattern=r"^[A-Z]{3}$")
    sources: Sources
    # the owner's choice where the screen of its figures misreads it (a turnaround, one good year)
    strategy: Strategy | None = None
    # a company whose trials we follow: its name as ClinicalTrials.gov gives the lead sponsor
    trials_sponsor: str | None = Field(default=None, min_length=1)
    # false: the owner's broker does not offer it yet; it is followed for the day it does
    buyable: bool = True

    @model_validator(mode="after")
    def _euronext_needs_a_euronext_listing(self) -> Company:
        if self.sources.prices == "euronext" and self.listing.mic not in EURONEXT_MICS:
            msg = f"{self.slug}: prices: euronext needs a Euronext listing, not {self.listing.mic}"
            raise ValueError(msg)
        return self

    @property
    def needs_lei(self) -> bool:
        """ESEF filings are found by LEI; `wl resolve-ids` looks it up from the ISIN."""
        return self.sources.financials == "esef" and self.lei is None


class RetiredCompany(Company):
    """A company that left the watchlist and keeps its record, so it can come back."""

    retired_on: date
    reason: str = Field(min_length=1)

    def reinstated(self) -> Company:
        """Its entry as it stood on the watchlist."""
        return Company.model_validate(self.model_dump(exclude={"retired_on", "reason"}))


class Watchlist(_Frozen):
    companies: tuple[Company, ...]
    # left the list: only their month-end closes and research are still read, for the record
    retired: tuple[RetiredCompany, ...] = ()

    @model_validator(mode="after")
    def _unique_slugs(self) -> Watchlist:
        slugs = [c.slug for c in self.with_retired]
        dupes = sorted({s for s in slugs if slugs.count(s) > 1})
        if dupes:
            msg = f"duplicate slugs in watchlist: {', '.join(dupes)}"
            raise ValueError(msg)
        return self

    @property
    def with_retired(self) -> tuple[Company, ...]:
        """Every company with a record: those on the list, then those that left it."""
        return (*self.companies, *self.retired)

    def get(self, slug: str) -> Company:
        for company in self.companies:
            if company.slug == slug:
                return company
        msg = f"unknown company slug: {slug}"
        raise KeyError(msg)

    def currencies(self) -> set[str]:
        """Every currency the figures need; a retired company's closes are still read in EUR."""
        return {
            *(c.listing.ccy for c in self.with_retired),
            *(c.reporting_ccy for c in self.companies),
        }


def load_watchlist(path: Path) -> Watchlist:
    raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Watchlist.model_validate(raw)
