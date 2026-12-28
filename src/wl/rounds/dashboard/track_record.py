"""The dashboard's track record: how the scores did as logged, tried on the past, after reviews."""

from __future__ import annotations

from statistics import fmean, median
from typing import TYPE_CHECKING

from wl.rounds.values import mapping, mappings, number, rounded, text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from wl.rounds.dashboard.sources import Sources
    from wl.rounds.values import Fields
    from wl.store import Row

HISTORY = "history"  # the own-history part, whose backtest has a section of its own
BUCKETS = ("high", "mid", "low")
GROUP_FACTS = ("companies", "median_excess_pct", "leans_on", "without_pct")

type Cases = Sequence[tuple[str, float]]  # each case's company and its excess return
type Group = tuple[str, str, str, str]  # horizon, part, benchmark and bucket


def track_status(sources: Sources) -> list[Row]:
    logged = mapping(sources.record["logged"])
    return [{key: logged[key] for key in ("since", "latest", "days", "months", "next_outcome_due")}]


def track_verdicts(sources: Sources) -> list[Row]:
    """Give each verdict's record, split by how its companies are held (position or small bet)."""
    return [
        {
            "key": f"{r['horizon']}|{r['bet']}|{r['verdict']}|{r['benchmark']}",
            "horizon": r["horizon"], "bet": r["bet"], "verdict": r["verdict"],
            "benchmark": r["benchmark"], "observations": r["observations"],
            "companies": r["companies"], "months": r["months"], "since": r["since"],
            "avg_excess_pct": rounded(r, "avg_excess_pct", 1),
            "median_excess_pct": rounded(r, "median_excess_pct", 1),
            "hit_pct": rounded(r, "hit_pct", 0),
            "avg_return_pct": rounded(r, "avg_return_pct", 1),
            "worst_return_pct": rounded(r, "worst_return_pct", 1), "meaningful": r["meaningful"],
        }
        for r in mappings(mapping(sources.record["logged"])["verdicts"])
    ]  # fmt: skip


def track_parts(sources: Sources) -> list[Row]:
    return [_part_row(r) for r in mappings(mapping(sources.record["logged"])["parts"])]


def history_backtest(sources: Sources) -> list[Row]:
    return [_part_row(r) for r in _backtest(sources) if r["part"] == HISTORY]


def parts_backtest(sources: Sources) -> list[Row]:
    """Give the backtest of the composite and of the parts graded from filed figures."""
    groups = _cases_by_group(sources)
    return [_with_groups(_part_row(r), groups) for r in _backtest(sources) if r["part"] != HISTORY]


def track_views(sources: Sources) -> list[Row]:
    """Give what followed each review that moved our view, from the first research round on."""
    return [
        {
            "key": f"{r['horizon']}|{r['change']}|{r['benchmark']}", "horizon": r["horizon"],
            "change": r["change"], "benchmark": r["benchmark"], "reviews": r["reviews"],
            "months": r["months"], "avg_excess_pct": rounded(r, "avg_excess_pct", 1),
            "hit_pct": rounded(r, "hit_pct", 0), "meaningful": r["meaningful"],
        }
        for r in mappings(sources.record["views"])
    ]  # fmt: skip


def score_cohorts(sources: Sources) -> list[Row]:
    return sources.store.query("""
        SELECT month || '|' || horizon AS key, month, horizon, due, count(*) AS companies,
               count(return_pct) AS known
        FROM score_outcomes GROUP BY ALL ORDER BY due, horizon
    """)


# ---------------------------------------------------------------- a part's record
def _backtest(sources: Sources) -> list[Fields]:
    return mappings(sources.record["backtest"])


def _part_row(r: Fields) -> Row:
    """Give a part's record over one horizon and benchmark, as part_record has it."""
    return {
        "key": f"{r['horizon']}|{r['part']}|{r['benchmark']}", "horizon": r["horizon"],
        "part": r["part"], "benchmark": r["benchmark"], "mean_ic": rounded(r, "mean_ic"),
        "months": r["months"], "positive_months_pct": rounded(r, "positive_months_pct", 0),
        "high_avg_excess_pct": rounded(r, "high_avg_excess_pct", 1), "high_n": r["high_n"],
        "mid_avg_excess_pct": rounded(r, "mid_avg_excess_pct", 1), "mid_n": r["mid_n"],
        "low_avg_excess_pct": rounded(r, "low_avg_excess_pct", 1), "low_n": r["low_n"],
        "meaningful": r["meaningful"],
    }  # fmt: skip


def _cases_by_group(sources: Sources) -> dict[Group, list[tuple[str, float]]]:
    """Read each group's cases, in the groups part_record averages (its limits: high, low)."""
    groups: dict[Group, list[tuple[str, float]]] = {}
    for r in sources.store.query("""
        SELECT c.name, b.horizon, b.part, x.benchmark, x.excess,
               CASE WHEN b.part_score >= 1 THEN 'high' WHEN b.part_score <= -1 THEN 'low'
                    ELSE 'mid' END AS bucket
        FROM backtests AS b
        JOIN companies AS c USING (slug)
        CROSS JOIN LATERAL (VALUES ('peers', b.excess_peers_pct), ('index', b.excess_index_pct))
            AS x(benchmark, excess)
        WHERE b.part <> 'history' AND x.excess IS NOT NULL
    """):
        group = (str(r["horizon"]), text(r, "part"), text(r, "benchmark"), text(r, "bucket"))
        groups.setdefault(group, []).append((text(r, "name"), number(r, "excess")))
    return groups


def _with_groups(row: Row, groups: Mapping[Group, Cases]) -> Row:
    """Add what stands behind each of the part's three averages."""
    found = dict(row)
    for bucket in BUCKETS:
        group = (str(row["horizon"]), str(row["part"]), str(row["benchmark"]), bucket)
        cases = groups.get(group, ())
        if len(cases) != row[f"{bucket}_n"]:
            msg = f"{row['key']}: {len(cases)} {bucket} cases, not {row[f'{bucket}_n']}"
            raise ValueError(msg)
        facts = group_facts(cases) if cases else {}
        found |= {f"{bucket}_{name}": facts.get(name) for name in GROUP_FACTS}
    return found


def group_facts(cases: Cases) -> Row:
    """Say what an average hides: its companies, its middle result, and whom it leans on most.

    That is the company whose cases, left out, move the average furthest; none in a group of one.
    """
    companies = dict.fromkeys(company for company, _ in cases)
    average = fmean(excess for _, excess in cases)
    without = {
        company: fmean(excess for other, excess in cases if other != company)
        for company in companies
        if len(companies) > 1
    }
    leans_on = max(without, key=lambda c: (abs(without[c] - average), c), default=None)
    return {
        "companies": len(companies),
        "median_excess_pct": round(median(excess for _, excess in cases), 1),
        "leans_on": leans_on,
        "without_pct": round(without[leans_on], 1) if leans_on else None,
    }
