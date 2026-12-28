"""Say which industry files need attention before a round.

An industry file is flagged for:

- no ``sector:``, which leaves its companies off the dashboard's sector chart;
- a long-term or hype reading reviewed more than ``STALE_DAYS`` ago (each is looked at about
  once a quarter);
- a peer that is not excluded and has no ``reported:`` figures, except in an industry that
  compares on the data source's latest quarter;
- report figures for a fiscal year that ended more than ``REPORT_DAYS`` ago, when a newer annual
  report is likely out.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from wl.rounds.values import Fields, mapping, mappings, yaml_fields

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

STALE_DAYS = 100
REPORT_DAYS = 456  # a fiscal year end plus fifteen months
READINGS = ("long_term", "hype")
# metrics compared on the data source's latest quarter, whose peers need no report figures
LATEST_QUARTER_METRICS = ("price_cash",)


def flags_by_industry(directory: Path, today: date) -> dict[str, list[str]]:
    """Return what each industry file needs, an empty list where it needs nothing."""
    return {path.stem: flags(yaml_fields(path), today) for path in sorted(directory.glob("*.yaml"))}


def flags(industry: Fields, today: date) -> list[str]:
    peers = [peer for peer in mappings(industry.get("peers")) if not peer.get("exclude")]
    needs_report_figures = industry.get("metric") not in LATEST_QUARTER_METRICS
    return [
        *([] if industry.get("sector") else ["no sector"]),
        *_stale_readings(industry, today),
        *(_peers_without_figures(peers) if needs_report_figures else []),
        *_old_reports(peers, today),
    ]


def _stale_readings(industry: Fields, today: date) -> list[str]:
    reviewed = {name: mapping(industry.get(name)).get("reviewed") for name in READINGS}
    return [
        f"{name} reviewed {day}"
        for name, day in reviewed.items()
        if day is None or _days_since(day, today) > STALE_DAYS
    ]


def _peers_without_figures(peers: Sequence[Fields]) -> list[str]:
    missing = [str(peer["yahoo"]) for peer in peers if "reported" not in peer]
    return [f"no report figures: {', '.join(missing)}"] if missing else []


def _old_reports(peers: Sequence[Fields], today: date) -> list[str]:
    ends = [(peer["yahoo"], mapping(peer.get("reported")).get("period_end")) for peer in peers]
    old = [
        f"{symbol} ({end})"
        for symbol, end in ends
        if end is not None and _days_since(end, today) > REPORT_DAYS
    ]
    return [f"newer report likely: {', '.join(old)}"] if old else []


def _days_since(day: object, today: date) -> int:
    return (today - date.fromisoformat(str(day))).days
