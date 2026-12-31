"""Build the dashboard's data files, one JSON file per table or chart, and their manifest.

A file holds its rows and how they were made: the source of the function that built them and its
inputs, which the dashboard shows. ``manifest.json`` gives each file's name and the sha256 of its
bytes; no build time goes into a file, so unchanged inputs give the same hash.
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wl.rounds.dashboard import events, figures, list_health, page_rows, scores, track_record
from wl.rounds.dashboard.sources import Sources
from wl.rounds.manifests import changed_since, digest, write_manifest

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import date
    from pathlib import Path

    from wl.rounds.workspace import Workspace
    from wl.store import Row, Store


@dataclass(frozen=True, slots=True)
class Dataset:
    build: Callable[[Sources], list[Row]]
    title: str
    inputs: str  # where the rows come from, in words


DATASETS = {
    "research_log": Dataset(
        page_rows.research_log,
        "Research log",
        "companies/<slug>.md (evidence log), each round's change and its grounds from "
        "research/<slug>.yaml",
    ),
    "companies": Dataset(
        page_rows.companies,
        "Company briefs",
        "companies/<slug>.md (business, latest research update) and research/<slug>.yaml "
        "(thesis, view and its grounds, latest review)",
    ),
    "metrics": Dataset(
        page_rows.metrics,
        "Reported figures",
        "companies/<slug>.md: the metric history table of reported figures",
    ),
    "checks": Dataset(
        events.checks,
        "Checks",
        "research/<slug>.yaml: the checks, open first, each with the day it is answered on "
        "(marts.check_dates)",
    ),
    "calendar": Dataset(
        events.calendar,
        "Calendar",
        "watchlist-data: the calendar from the first research round on (our notes and Yahoo); why "
        "and watch from event_notes/<slug>.yaml",
    ),
    "valuation": Dataset(
        figures.valuation,
        "Valuation",
        "watchlist-data: the valuation view (prices, ECB FX, filed financials)",
    ),
    "results_signals": Dataset(
        figures.results_signals,
        "Signals of the latest results",
        "watchlist-data: the revenue and margin signals (marts.signals, fundamental), the newest "
        "per company and measure: the trailing twelve months against the last fiscal year where "
        "quarterly figures exist",
    ),
    "financials": Dataset(
        figures.financials,
        "Annual financials",
        f"watchlist-data: fin_annual, the last {figures.FIN_YEARS} fiscal years, in millions",
    ),
    "positions": Dataset(
        figures.positions,
        "Positions",
        "watchlist-data: open positions worked out from trades.yaml (average cost, fees in; EUR "
        "at each trade day's ECB rate)",
    ),
    "trades": Dataset(
        figures.trades,
        "Trades",
        "trades.yaml: our own buys and sells, without the broker's order ids",
    ),
    "position_signals": Dataset(
        figures.position_signals,
        "Position signals",
        "watchlist-data: the position signals (a thesis that moved on a holding, a holding far "
        "from its cost; buy and sell calls come from the decision score)",
    ),
    "scores": Dataset(
        scores.scores,
        "Decision scores",
        "watchlist-data: the decision score per company (marts.scores)",
    ),
    "score_parts": Dataset(
        scores.score_parts,
        "Parts of the score",
        "watchlist-data: the score's parts and their reasons",
    ),
    "score_weights": Dataset(
        scores.score_weights,
        "Weights of the score",
        "watchlist-data: each ruleset's parts and weights (marts.score_weights)",
    ),
    "own_history": Dataset(
        scores.own_history,
        "Multiples over time",
        "watchlist-data: each company's multiple month by month, the one its score compares with "
        "its own past (marts.valuation_history)",
    ),
    "peers": Dataset(
        scores.peers,
        "Peers",
        "industries/<key>.yaml peers, with ratios from Yahoo's raw amounts",
    ),
    "industry_compare": Dataset(
        scores.industry_compare,
        "Companies against their industry",
        "watchlist-data: each company's multiple against its peer median and the aggregated "
        "industry average, with the average's date (marts.peer_valuation)",
    ),
    "industries": Dataset(
        scores.industries,
        "Industry readings",
        "industries/<key>.yaml: the long-term trend and the hype reading, with their evidence",
    ),
    "prices": Dataset(
        figures.prices,
        "Daily closes",
        f"watchlist-data: raw_prices daily closes for the last {figures.PRICE_DAYS} days",
    ),
    "track_status": Dataset(
        track_record.track_status,
        "Score log",
        "watchlist-data: since when scores are logged and when the first outcome is due (the "
        "track_record tool's `logged`)",
    ),
    "track_verdicts": Dataset(
        track_record.track_verdicts,
        "Verdicts against what followed",
        "watchlist-data: how the logged verdicts did against peers and the world index "
        "(marts.track_record)",
    ),
    "track_parts": Dataset(
        track_record.track_parts,
        "Parts against what followed",
        "watchlist-data: how each logged part foretold the excess return (marts.part_record, "
        "source logged)",
    ),
    "history_backtest": Dataset(
        track_record.history_backtest,
        "Own history tried on the past",
        "watchlist-data: the own-history part tried on ten years of month-ends "
        "(marts.part_record, source backtest)",
    ),
    "parts_backtest": Dataset(
        track_record.parts_backtest,
        "Other parts tried on the past",
        "watchlist-data: the parts graded from filed figures and their composite on today's "
        "weights, tried on past month-ends (marts.part_record, source backtest), with the "
        "companies and the middle result behind each average (marts.backtests)",
    ),
    "track_views": Dataset(
        track_record.track_views,
        "After a review moved our view",
        "watchlist-data: what followed each review that moved our view, against peers and the "
        "world index (marts.view_record)",
    ),
    "score_cohorts": Dataset(
        track_record.score_cohorts,
        "When outcomes are known",
        "watchlist-data: logged score months and the date each horizon's outcome becomes known "
        "(marts.score_outcomes)",
    ),
    "bench": Dataset(
        list_health.bench,
        "Next in line for the watchlist",
        "watchlist-data: the companies that could join the watchlist, ranked by the selection's "
        "screen (marts.candidate_screen), with the latest look at each",
    ),
    "changes": Dataset(
        list_health.changes,
        "Changes to the watchlist",
        "watchlist-data: every company that joined or left the watchlist, with the rule and the "
        "reason (selection_log)",
    ),
    "sectors": Dataset(
        list_health.sectors,
        "Watchlist and candidates by sector",
        "watchlist-data: the watchlist's companies, what is held and the candidates in each of "
        "the eleven market sectors (sector in industries/<key>.yaml)",
    ),
    "company_health": Dataset(
        list_health.company_health,
        "Watchlist health by company",
        "watchlist-data: each company's sector, the state of our work on it (reviews, checks, "
        "accounts, score) and what the market says (price against its 200-day average, "
        f"insiders' own trades of {list_health.INSIDER_DAYS} days, shares sold short)",
    ),
    "screen_results": Dataset(
        list_health.screen_results,
        "What the screen did with the candidates",
        "watchlist-data: how many candidates the selection's screen passed, and why it turned "
        "the others down (marts.candidate_screen)",
    ),
    "list_limits": Dataset(
        list_health.list_limits,
        "Size limits of the watchlist",
        "selection.yaml: the watchlist's target, smallest and largest size",
    ),
}


@dataclass(frozen=True, slots=True)
class Built:
    """The files written: each one's rows and hash, and what the event notes lack."""

    rows: dict[str, int]
    manifest: dict[str, str]
    note_gaps: tuple[str, ...]

    def changed_since(self, manifest: Path) -> list[str]:
        return changed_since(self.manifest, manifest)


def build(store: Store, workspace: Workspace, out: Path, today: date) -> Built:
    sources = Sources.read(store, workspace, today)
    out.mkdir(parents=True, exist_ok=True)
    rows = {name: dataset.build(sources) for name, dataset in DATASETS.items()}
    manifest: dict[str, str] = {}
    for name in sorted(rows):
        content = _content(DATASETS[name], rows[name])
        (out / f"{name}.json").write_bytes(content)
        manifest[name] = digest(content)
    write_manifest(out, manifest)
    return Built(
        rows={name: len(found) for name, found in rows.items()},
        manifest=manifest,
        note_gaps=tuple(events.note_gaps(sources)),
    )


def _content(dataset: Dataset, rows: list[Row]) -> bytes:
    code = {
        "label": f"{dataset.build.__module__}.{dataset.build.__name__}",
        "value": inspect.getsource(dataset.build),
        "type": "code",
        "lang": "python",
    }
    meta = [code, {"label": "Input", "value": dataset.inputs}]
    return json.dumps({"rows": rows, "meta": meta}, default=str).encode()
