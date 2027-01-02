"""Change the watchlist or the trades file and publish the result at once.

Adding or updating a company edits ``watchlist.yaml``, fetches that company's prices and
financials, rebuilds the marts and rewrites the dashboard exports. If its prices cannot be
fetched the change is undone, so the list never gains an entry that shows nothing.

Retiring a company takes it off the list and keeps its record: month-end closes, research and
logged scores, so the track record still counts it and it can be reinstated. Removing one
drops its data.

Adding or removing trades edits ``trades.yaml`` and reloads it. A trade goes in at its place
by date. A trade that does not fit (an unknown company, a sell of more than is held) is
refused before the file is touched.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from wl import trades_file, watchlist_file
from wl.config import load_watchlist
from wl.export import write_exports
from wl.models import OWNER, ListChange, ListChangeKind
from wl.pipeline import CORE_JOBS, Job, RunReport, rebuild, run_refresh
from wl.sources.trades import (
    SHARE_ROUNDING,
    NewTrade,
    TradeEntry,
    parse_entries,
    shares_held,
    to_trades,
)
from wl.store import Store

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from wl.config import Company
    from wl.settings import Settings


class ChangeRefusedError(ValueError):
    """The change was undone; the message says why and what to check."""


@dataclass(frozen=True)
class Change:
    report: list[str]  # the refresh report lines for the company
    hints: list[str]  # what is still missing, and how to fill it in


@dataclass(frozen=True, slots=True)
class Why:
    """Why a company joins or leaves, for the store's record of the list's changes."""

    rule: str
    reason: str
    today: date

    @classmethod
    def owner(cls, reason: str = "The owner's choice") -> Why:
        """Give the reason for a change the owner made by hand, today."""
        return cls(OWNER, reason, datetime.now(UTC).date())


@dataclass(frozen=True, slots=True)
class TradesFiled:
    trade_ids: tuple[str, ...]  # the ids filed under, in the order given: given or made up
    report: list[str]  # the refresh report lines for the trades


def add_company(
    settings: Settings, company: Company, *, force: bool = False, why: Why | None = None
) -> Change:
    """Put a new company on the watchlist and fetch its data; ``force`` keeps it without prices."""
    change = _apply(settings, company, watchlist_file.add, force=force, undo=_forget)
    _log(settings, company, "added", why or Why.owner())
    return change


def reinstate_company(settings: Settings, slug: str, why: Why | None = None) -> Change:
    """Put a retired company back on the watchlist and fetch its data again."""
    path = _existing(settings.watchlist_path)
    retired = {c.slug: c for c in load_watchlist(path).retired}
    if slug not in retired:
        msg = f"{slug!r} is not among the retired companies"
        raise ChangeRefusedError(msg)

    def edit(file: Path, returning: Company) -> str:
        return watchlist_file.reinstate(file, returning.slug)

    company = retired[slug].reinstated()
    change = _apply(settings, company, edit, force=False, undo=_shelve)
    _log(settings, company, "added", why or Why.owner())
    return change


def retire_company(settings: Settings, slug: str, why: Why) -> None:
    """Take a company off the watchlist but keep its record; one the owner holds stays."""
    path = _existing(settings.watchlist_path)
    if _shares_held(settings, slug) > SHARE_ROUNDING:
        msg = f"{slug} is held (trades.yaml), and a company that is held never retires"
        raise ChangeRefusedError(msg)
    watchlist_file.retire(path, slug, why.today, why.reason)
    (company,) = (c for c in load_watchlist(path).retired if c.slug == slug)
    _shelve(settings, slug)
    _log(settings, company, "retired", why)
    _export(settings)


def set_buyable(settings: Settings, slug: str, *, buyable: bool, today: date) -> bool:
    """Say whether the owner's broker offers a company; return whether that changed anything."""
    path = _existing(settings.watchlist_path)
    listed = {c.slug: c for c in load_watchlist(path).companies}
    if slug not in listed:
        msg = f"{slug!r} is not on the watchlist"
        raise ChangeRefusedError(msg)
    if listed[slug].buyable == buyable:
        return False
    company = listed[slug].model_copy(update={"buyable": buyable})
    watchlist_file.replace(path, company)
    with Store.open(settings) as store:
        store.sync_watchlist(load_watchlist(path))
    rebuild(settings)
    change: ListChangeKind = "buyable" if buyable else "not_buyable"
    reason = "Your broker offers it now" if buyable else "Your broker does not offer it"
    _log(settings, company, change, Why(OWNER, reason, today))
    _export(settings)
    return True


def update_company(settings: Settings, company: Company, *, force: bool = False) -> Change:
    """Replace a company's entry (same slug) and fetch its data again from the new entry."""
    return _apply(settings, company, watchlist_file.replace, force=force, undo=_refetch)


def remove_company(settings: Settings, slug: str) -> None:
    """Take a company off the watchlist and drop its data (a later add fetches it again).

    One with trades stays: the trades file would name a company that is on no list.
    """
    path = _existing(settings.watchlist_path)
    if any(entry.slug == slug for entry in trades_file.read(settings.trades_path)):
        msg = f"{slug} has trades (trades.yaml); retire it instead, which keeps its record"
        raise ChangeRefusedError(msg)
    watchlist_file.remove(path, slug)
    _forget(settings, slug)
    _export(settings)


def add_trade(settings: Settings, trade: NewTrade, today: date) -> TradesFiled:
    """File a reported trade (dated today unless it says otherwise) and reload the trades."""
    return add_trades(settings, [trade], today)


def add_trades(settings: Settings, trades: Sequence[NewTrade], today: date) -> TradesFiled:
    """File several trades, each at its place by date, all or none, and reload the trades once.

    The whole list they make is checked before the file is touched, so a backdated sell that
    leaves a later sell short is refused with the rest.
    """
    if not trades:
        msg = "no trades given"
        raise ChangeRefusedError(msg)
    watchlist = load_watchlist(_existing(settings.watchlist_path))
    path = settings.trades_path
    try:
        listed = trades_file.read(path)
        taken = {entry.id for entry in listed}
        new: list[TradeEntry] = []
        for trade in trades:
            entry = _filed(trade, taken, today)
            taken.add(entry.id)
            new.append(entry)
        to_trades(trades_file.merge(listed, new), watchlist)
    except ValueError as exc:
        raise ChangeRefusedError(str(exc)) from exc
    previous = trades_file.add(path, new)
    report = _reload_trades(settings, lambda: trades_file.restore(path, previous))
    return TradesFiled(trade_ids=tuple(entry.id for entry in new), report=report)


def remove_trade(settings: Settings, trade_id: str) -> list[str]:
    """Take a trade out of the trades file and reload it; returns the refresh report."""
    watchlist = load_watchlist(_existing(settings.watchlist_path))
    path = settings.trades_path
    try:
        to_trades([e for e in trades_file.read(path) if e.id != trade_id], watchlist)
    except ValueError as exc:
        msg = f"removing {trade_id} leaves the trades inconsistent: {exc}"
        raise ChangeRefusedError(msg) from exc
    previous = trades_file.remove(path, trade_id)
    return _reload_trades(settings, lambda: trades_file.restore(path, previous))


def _filed(trade: NewTrade, taken: set[str], today: date) -> TradeEntry:
    """Give a reported trade the date and id it is filed under."""
    day = trade.date or today
    if trade.id in taken:
        msg = f"a trade with id {trade.id!r} is already listed"
        raise ValueError(msg)
    trade_id = trade.id or _unused_id(f"{trade.slug}-{day:%Y%m%d}", taken)
    return TradeEntry(id=trade_id, date=day, **trade.model_dump(exclude={"id", "date"}))


def _unused_id(stem: str, taken: set[str]) -> str:
    """Return the first of stem-1, stem-2, ... that no trade uses yet."""
    return next(f"{stem}-{n}" for n in range(1, len(taken) + 2) if f"{stem}-{n}" not in taken)


def _reload_trades(settings: Settings, undo: Callable[[], None]) -> list[str]:
    """Load the edited file into the store; put the file back if it does not load.

    A file that fails to load writes nothing, so the store keeps the trades it had.
    """
    (report,) = run_refresh(settings, load_watchlist(settings.watchlist_path), [Job.TRADES])
    if report.failed:
        undo()
        raise ChangeRefusedError("; ".join(report.failed.values()))
    return report.lines()


def _apply(
    settings: Settings,
    company: Company,
    edit: Callable[[Path, Company], str],
    *,
    force: bool,
    undo: Callable[[Settings, str], None],
) -> Change:
    path = _existing(settings.watchlist_path)
    previous = edit(path, company)
    reports = run_refresh(settings, load_watchlist(path), CORE_JOBS, slugs=[company.slug])
    problem = _price_problem(reports, company.slug)
    if problem and not force:
        watchlist_file.restore(path, previous)
        undo(settings, company.slug)
        msg = (
            f"no prices for {company.slug} ({problem}), so the watchlist was left unchanged. "
            "Check the listing (ticker, yahoo symbol, mic) and isin, or pass force=true to keep "
            "the entry anyway."
        )
        raise ChangeRefusedError(msg)
    _export(settings)
    report = [line for r in reports if r.job is not Job.FX for line in r.lines()]
    return Change(report=report, hints=_hints(settings, company, reports))


def _price_problem(reports: list[RunReport], slug: str) -> str | None:
    for report in reports:
        if report.job is Job.PRICES:
            return report.failed.get(slug) or report.skipped.get(slug)
    return None


def _hints(settings: Settings, company: Company, reports: list[RunReport]) -> list[str]:
    financials = next(r for r in reports if r.job is Job.FINANCIALS)
    if company.slug in financials.ok:
        return []
    if company.sources.financials == "manual":
        path = settings.manual_dir / f"{company.slug}.yaml"
        return [f"type its annual figures into {path} (see financials.example/), then refresh"]
    if company.needs_lei:
        return ["add its LEI (lookup_company finds it) so its ESEF filings can be found"]
    typed = settings.manual_dir / f"{company.slug}.yaml"
    hint = (
        "its financials did not load; see the report for the reason. A recent spin-off has no "
        f"annual report yet: type its last years into {typed}"
    )
    return [hint]


def _forget(settings: Settings, slug: str) -> None:
    """Drop a company's data and bring the companies table back in line with the file."""
    with Store.open(settings) as store:
        store.delete_company(slug)
        store.sync_watchlist(load_watchlist(settings.watchlist_path))
    rebuild(settings)


def _shelve(settings: Settings, slug: str) -> None:
    """Drop what a retired company no longer needs and bring the store in line with the file."""
    with Store.open(settings) as store:
        store.retire_company(slug)
        store.sync_watchlist(load_watchlist(settings.watchlist_path))
    rebuild(settings)


def _log(settings: Settings, company: Company, change: ListChangeKind, why: Why) -> None:
    with Store.open(settings) as store:
        store.log_change(
            ListChange(
                date=why.today, slug=company.slug, name=company.name, change=change,
                rule=why.rule, reason=why.reason,
            )
        )  # fmt: skip


def _shares_held(settings: Settings, slug: str) -> float:
    path = settings.trades_path
    entries = parse_entries(path.read_text(encoding="utf-8")) if path.exists() else ()
    return shares_held(entries).get(slug, 0.0)


def _refetch(settings: Settings, slug: str) -> None:
    """Fetch a company's data again from its (restored) entry."""
    run_refresh(settings, load_watchlist(settings.watchlist_path), CORE_JOBS, slugs=[slug])


def _export(settings: Settings) -> None:
    with Store.open(settings, read_only=True) as store:
        write_exports(store, settings.export_dir)


def _existing(path: Path) -> Path:
    if not path.exists():
        msg = f"{path} not found; start from watchlist.example.yaml"
        raise ChangeRefusedError(msg)
    return path
