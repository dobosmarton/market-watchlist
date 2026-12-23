"""The bench: companies looked at for a place on the watchlist, and the owner's controls.

One YAML file per candidate in the candidates directory (``candidates/<slug>.yaml``,
gitignored; ``candidates.example/`` shows the format): who it is, the watchlist entry it would
get, and dated first looks with the second opinion on each. ``selection.yaml`` holds the
owner's controls: whether the selection may change the list, its size, and the names it never
retires or proposes. Without that file the selection is off and the defaults apply.

``marts.candidate_screen`` and ``marts.selection`` read them; nothing here reaches the score.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise
from typing import TYPE_CHECKING, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from wl.config import Company
from wl.models import (
    Bench,
    Candidate,
    CandidateLook,
    FoundBy,
    LookVerdict,
    SelectionLimits,
    SelectionName,
)
from wl.sources.base import ProviderError

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from wl.config import Watchlist
    from wl.models import SelectionNameKind

# the markets we follow, where a candidate may be listed, each with the suffix of its Yahoo symbols
MARKETS = {
    "XNYS": "", "XNAS": "", "XNGS": "", "XNMS": "", "XNCM": "", "XASE": "",
    "XTSE": "TO", "XLON": "L", "XETR": "DE", "XFRA": "F", "XPAR": "PA", "XAMS": "AS",
    "XBRU": "BR", "XLIS": "LS", "XDUB": "IR", "XMSM": "IR", "XMIL": "MI", "XMAD": "MC",
    "XSWX": "SW", "XWBO": "VI", "XOSL": "OL", "XSTO": "ST", "XCSE": "CO", "XHEL": "HE",
    "XBUD": "BD",
}  # fmt: skip


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Source(_Strict):
    claim: str = Field(min_length=1)
    url: str = Field(pattern=r"^https?://")
    quote: str = Field(min_length=1)


class _Second(_Strict):
    date: date
    agrees: bool
    note: str = Field(min_length=1)


class _Look(_Strict):
    date: date
    verdict: LookVerdict
    case_for: str = Field(min_length=1)
    risks: str = Field(min_length=1)
    next_results: date | None = None
    sources: tuple[_Source, ...] = Field(min_length=1)
    second: _Second | None = None

    @model_validator(mode="after")
    def _second_opinion_comes_after(self) -> Self:
        if self.second is not None and self.second.date < self.date:
            msg = f"look {self.date}: its second opinion is dated before it ({self.second.date})"
            raise ValueError(msg)
        return self


class _File(_Strict):
    name: str = Field(min_length=1)
    yahoo: str = Field(min_length=1)
    industry: str = Field(pattern=r"^[a-z0-9-]+$")
    found_by: FoundBy
    buyable: bool | None = None  # whether the owner's broker offers it; None: not checked
    entry: Company | None = None
    looks: tuple[_Look, ...] = ()

    @model_validator(mode="after")
    def _one_look_a_day_oldest_first(self) -> Self:
        if any(later.date <= earlier.date for earlier, later in pairwise(self.looks)):
            msg = "looks must be oldest first, at most one a day"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _a_promote_can_be_added(self) -> Self:
        promoted = bool(self.looks) and self.looks[-1].verdict == "promote"
        if promoted and self.entry is None:
            msg = "a promote needs the watchlist entry it would get (entry)"
            raise ValueError(msg)
        if promoted and self.buyable is None:
            msg = "a promote needs the broker checked: does it offer the share (buyable)?"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _entry_is_this_listing(self) -> Self:
        if self.entry is None:
            return self
        listing = self.entry.listing
        if listing.yahoo != self.yahoo:
            msg = f"entry is listed as {listing.yahoo}, the candidate as {self.yahoo}"
            raise ValueError(msg)
        if listing.mic not in MARKETS:
            msg = f"entry is listed on {listing.mic}, which is no market we follow"
            raise ValueError(msg)
        return self


class _Controls(_Strict):
    enabled: bool = False
    target: int = Field(default=37, ge=1)
    min: int = Field(default=34, ge=1)
    max: int = Field(default=40, ge=1)
    outside: int = Field(default=5, ge=0)
    pinned: tuple[str, ...] = ()
    blocked: tuple[str, ...] = ()
    mics: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _sizes_in_order(self) -> Self:
        if not self.min <= self.target <= self.max:
            msg = f"min {self.min}, target {self.target} and max {self.max} must be in that order"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _markets_we_follow(self) -> Self:
        unknown = sorted(set(self.mics) - MARKETS.keys())
        if unknown:
            msg = f"mics we do not follow: {', '.join(unknown)}"
            raise ValueError(msg)
        return self


def load_bench(directory: Path, controls: Path, watchlist: Watchlist) -> Bench:
    """Read every candidate file and the owner's controls; one bad file fails the whole read."""
    paths = sorted(directory.glob("*.yaml")) if directory.is_dir() else []
    files = {path.stem: _read(path) for path in paths}
    chosen = _read_controls(controls)
    names = (
        *_names("pinned", chosen.pinned),
        *_names("blocked", chosen.blocked),
        *_names("market", _suffixes(chosen, watchlist)),
        *_names("followed", MARKETS.values()),
    )
    return Bench(
        candidates=tuple(_candidate(key, file) for key, file in files.items()),
        looks=tuple(_look(key, look) for key, file in files.items() for look in file.looks),
        limits=SelectionLimits(
            enabled=chosen.enabled,
            target=chosen.target,
            min=chosen.min,
            max=chosen.max,
            outside=chosen.outside,
        ),
        names=names,
    )


def load_entry(directory: Path, key: str) -> Company:
    """Read the watchlist entry a candidate would get, buyable unless its file says otherwise."""
    path = directory / f"{key}.yaml"
    file = _read(path)
    if file.entry is None:
        msg = f"{path}: no watchlist entry"
        raise ProviderError(msg)
    buyable = True if file.buyable is None else file.buyable
    return file.entry.model_copy(update={"buyable": buyable})


def _read(path: Path) -> _File:
    try:
        file = _File.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (ValidationError, yaml.YAMLError, OSError) as exc:
        msg = f"{path}: {exc}"
        raise ProviderError(msg) from exc
    if file.entry is not None and file.entry.slug != path.stem:
        msg = f"{path}: its entry's slug is {file.entry.slug!r}, not the file's name"
        raise ProviderError(msg)
    return file


def _read_controls(path: Path) -> _Controls:
    if not path.exists():
        return _Controls()
    try:
        return _Controls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    except (ValidationError, yaml.YAMLError) as exc:
        msg = f"{path}: {exc}"
        raise ProviderError(msg) from exc


def _suffixes(controls: _Controls, watchlist: Watchlist) -> Iterable[str]:
    """List the Yahoo suffixes of the broker's markets: those named, else those of today's list."""
    if controls.mics:
        return {MARKETS[mic] for mic in controls.mics}
    return {_suffix(company.listing.yahoo) for company in watchlist.companies}


def _suffix(symbol: str) -> str:
    """Return the market part of a Yahoo symbol: ``DE`` for ``WID.DE``, nothing for a US listing."""
    return symbol.rpartition(".")[2] if "." in symbol else ""


def _names(kind: SelectionNameKind, values: Iterable[str]) -> tuple[SelectionName, ...]:
    return tuple(SelectionName(kind=kind, value=value) for value in sorted(set(values)))


def _candidate(key: str, file: _File) -> Candidate:
    return Candidate(
        key=key, symbol=file.yahoo, name=file.name, industry=file.industry,
        found_by=file.found_by, has_entry=file.entry is not None, buyable=file.buyable,
    )  # fmt: skip


def _look(key: str, look: _Look) -> CandidateLook:
    second = look.second
    return CandidateLook(
        key=key, date=look.date, verdict=look.verdict, case_for=look.case_for.strip(),
        risks=look.risks.strip(), next_results=look.next_results, sources=len(look.sources),
        second_date=second.date if second else None,
        second_agrees=second.agrees if second else None,
        second_note=second.note if second else None,
    )  # fmt: skip
