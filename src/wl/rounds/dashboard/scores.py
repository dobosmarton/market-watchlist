"""The dashboard's decision scores: verdicts, parts, and the comparisons behind them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from wl.rounds.values import rounded

if TYPE_CHECKING:
    from wl.rounds.dashboard.sources import Sources
    from wl.store import Row


# each company's latest change of verdict; `because` is empty for one from before its cause
# was logged
_LATEST_CHANGES = """
    SELECT slug, as_of, before_verdict, verdict, because FROM verdict_changes
    QUALIFY row_number() OVER (PARTITION BY slug ORDER BY as_of DESC) = 1
"""


def scores(sources: Sources) -> list[Row]:
    """Give each company's score, and since when and why its verdict is what it is."""
    changes = {(r["slug"], r["verdict"]): r for r in sources.store.query(_LATEST_CHANGES)}
    rows = sources.store.query("SELECT * FROM scores ORDER BY score DESC NULLS LAST, slug")
    return [{**_score(r), **_verdict_since(changes.get((r["slug"], r["verdict"])))} for r in rows]


def _score(r: Row) -> Row:
    return {
        "slug": r["slug"], "company": r["name"], "score": rounded(r, "score", 1),
        "verdict": r["verdict"], "action": r["action"], "gate": r["gate"],
        "coverage_pct": rounded(r, "coverage_pct", 0), "held": r["held"],
        "reasons": r["reasons"], "ruleset": r["ruleset"],
        "buy_from": rounded(r, "buy_from", 0), "sell_to": rounded(r, "sell_to", 0),
    }  # fmt: skip


def _verdict_since(change: Row | None) -> Row:
    """Say what brought the verdict in: nothing for one that never changed since the first log."""
    if change is None:
        return {"verdict_since": None, "verdict_before": None, "verdict_because": None}
    return {
        "verdict_since": change["as_of"],
        "verdict_before": change["before_verdict"],
        "verdict_because": change["because"],
    }


def score_parts(sources: Sources) -> list[Row]:
    return [
        {
            "key": f"{r['slug']}|{r['part']}", "slug": r["slug"], "part": r["part"],
            "metric": r["metric"], "score": rounded(r, "score"), "weight": rounded(r, "weight"),
            "reason": r["reason"],
        }
        for r in sources.store.query("SELECT * FROM score_parts ORDER BY slug, weight DESC, part")
    ]  # fmt: skip


def score_weights(sources: Sources) -> list[Row]:
    """Give each ruleset's parts, so the page shows a company only those its ruleset weighs."""
    rows = sources.store.query("SELECT * FROM score_weights ORDER BY ruleset, weight DESC, part")
    return [
        {
            "key": f"{r['ruleset']}|{r['part']}", "ruleset": r["ruleset"], "part": r["part"],
            "weight": rounded(r, "weight"),
        }
        for r in rows
    ]  # fmt: skip


def own_history(sources: Sources) -> list[Row]:
    rows = sources.store.query("""
        SELECT h.* FROM valuation_history AS h
        JOIN score_parts AS p ON p.slug = h.slug AND p.metric = h.metric AND p.part = 'history'
        ORDER BY h.slug, h.date, h.latest
    """)
    return [
        {
            # today's row can share its date with a month-end, so the key says which one it is
            "key": f"{r['slug']}|{r['metric']}|{r['date']}|{'today' if r['latest'] else 'month'}",
            "slug": r["slug"], "metric": r["metric"], "date": r["date"],
            "value": rounded(r, "value"), "latest": r["latest"],
        }
        for r in rows
    ]  # fmt: skip


def peers(sources: Sources) -> list[Row]:
    rows = sources.store.query("""
        SELECT m.slug, p.* FROM peer_multiples AS p
        JOIN raw_industry_members AS m ON m.industry = p.industry
        JOIN companies AS c ON c.slug = m.slug
        ORDER BY m.slug, p.name
    """)
    return [
        {
            "key": f"{r['slug']}|{r['symbol']}", "slug": r["slug"], "industry": r["industry"],
            "name": r["name"], "symbol": r["symbol"], "excluded": r["excluded"],
            "value": rounded(r, "value"), "basis": r["peer_data"],
        }
        for r in rows
    ]  # fmt: skip


def industry_compare(sources: Sources) -> list[Row]:
    return [
        {
            "slug": r["slug"], "industry": r["industry"], "industry_name": r["industry_name"],
            "metric": r["metric"], "value": rounded(r, "value"), "peers_used": r["peers_used"],
            "peer_median": rounded(r, "peer_median"), "benchmark": rounded(r, "benchmark"),
            "benchmark_industry": r["benchmark_industry"],
            "benchmark_region": r["benchmark_region"], "benchmark_as_of": r["benchmark_as_of"],
            "basis": r["basis"], "relative_pct": rounded(r, "relative_pct", 1),
            "peer_data": r["peer_data"], "trusted": r["trusted"],
            "yahoo_gap_pct": rounded(r, "ttm_gap_pct", 0),
        }
        for r in sources.store.query("SELECT * FROM peer_valuation ORDER BY slug")
    ]  # fmt: skip


def industries(sources: Sources) -> list[Row]:
    """Give each industry's two readings, their evidence and its companies on the list."""
    return sources.store.query("""
        SELECT i.key, i.name, i.region, i.metric, i.cyclical,
               (SELECT list(m.slug ORDER BY m.slug) FROM raw_industry_members AS m
                JOIN companies AS c ON c.slug = m.slug WHERE m.industry = i.key) AS companies,
               i.long_term_level, i.long_term_summary, i.long_term_reviewed,
               i.hype_level, i.hype_summary, i.hype_reviewed,
               (SELECT list({'kind': e.kind, 'claim': e.claim, 'date': e.date,
                             'source_url': e.source_url} ORDER BY e.kind, e.seq)
                FROM raw_industry_evidence AS e WHERE e.industry = i.key) AS evidence
        FROM raw_industries AS i ORDER BY i.key
    """)
