"""The dashboard's view of the watchlist itself: its health, sectors, candidates and changes."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from wl.rounds.dashboard.figures import billions
from wl.rounds.values import items, optional_number, rounded

if TYPE_CHECKING:
    from wl.rounds.dashboard.sources import Sources
    from wl.rounds.values import Fields
    from wl.store import Row

INSIDER_DAYS = 90  # how far back insiders' own purchases and sales count as recent
SHORT_FLOOR = 0.1  # per cent of the float: below it Yahoo's short interest is a mistake
LOOK_DAYS = 90  # how long a first look stands: look_days in candidate_screen's limits
SMALL_BET = "small bet"
# the eleven sectors of the common market classification, in the order the radar draws them
SECTORS = {
    "health_care": "Health care", "consumer_staples": "Consumer staples",
    "consumer_discretionary": "Consumer discretionary",
    "communication_services": "Communication services",
    "information_technology": "Information technology", "financials": "Financials",
    "real_estate": "Real estate", "industrials": "Industrials", "materials": "Materials",
    "energy": "Energy", "utilities": "Utilities",
}  # fmt: skip
NO_SECTOR = "No sector"


def bench(sources: Sources) -> list[Row]:
    """Give the candidates without a problem, and any other a look was written on."""
    rows = sources.store.query(
        """
        SELECT s.*, l.second_agrees, l.case_for, l.risks, l.next_results,
               least(l.date + ?::INTEGER, l.next_results) AS look_again
        FROM candidate_screen AS s
        LEFT JOIN raw_candidate_looks AS l ON l.key = s.key AND l.date = s.looked
        WHERE s.problem IS NULL OR s.looked IS NOT NULL
        ORDER BY s.rank NULLS LAST, s.name
        """,
        [LOOK_DAYS],
    )
    return [
        {
            "symbol": r["symbol"], "name": r["name"], "industry": r["industry"],
            "industry_name": r["industry_name"], "rank": r["rank"], "metric": r["metric"],
            "multiple": rounded(r, "multiple", 1), "peer_median": rounded(r, "peer_median", 1),
            "relative_pct": rounded(r, "relative_pct", 0),
            "market_cap_eur_bn": billions(r, "market_cap_eur", 1),
            "buyable": r["buyable"], "buyable_checked": r["buyable_checked"],
            "problem": r["problem"], "shortlisted": r["shortlisted"], "looked": r["looked"],
            "verdict": r["look_verdict"], "second_agrees": r["second_agrees"],
            "case_for": r["case_for"], "risks": r["risks"],
            "next_results": r["next_results"], "look_again": r["look_again"],
        }
        for r in rows
    ]  # fmt: skip


def changes(sources: Sources) -> list[Row]:
    return sources.store.query("""
        SELECT concat_ws('|', date, slug, change) AS key, date, slug, name AS company, change,
               rule, reason
        FROM selection_log ORDER BY date DESC, change, slug
    """)


def screen_results(sources: Sources) -> list[Row]:
    return sources.store.query("""
        SELECT coalesce(problem, 'passed') AS problem, count(*) AS companies
        FROM candidate_screen AS c GROUP BY c.problem
        ORDER BY c.problem IS NOT NULL, companies DESC, c.problem
    """)


def list_limits(sources: Sources) -> list[Row]:
    return sources.store.query("SELECT 'size' AS key, target, min, max FROM raw_selection")


def sectors(sources: Sources) -> list[Row]:
    """Give the watchlist's companies, those held and the candidates in each sector."""
    listed = _by_sector(sources, """
        SELECT i.sector, count(*) AS companies, count(*) FILTER (WHERE s.held) AS held
        FROM companies AS c
        LEFT JOIN raw_industry_members AS m ON m.slug = c.slug
        LEFT JOIN raw_industries AS i ON i.key = m.industry
        LEFT JOIN scores AS s ON s.slug = c.slug
        GROUP BY 1
    """)  # fmt: skip
    screened = _by_sector(sources, """
        SELECT i.sector, count(*) AS screened, count(*) FILTER (WHERE c.problem IS NULL) AS passed
        FROM candidate_screen AS c JOIN raw_industries AS i ON i.key = c.industry
        GROUP BY 1
    """)  # fmt: skip
    return [
        {
            "sector": name,
            "companies": listed.get(name, {}).get("companies", 0),
            "held": listed.get(name, {}).get("held", 0),
            "screened": screened.get(name, {}).get("screened", 0),
            "candidates": screened.get(name, {}).get("passed", 0),
        }
        for name in (*SECTORS.values(), *([NO_SECTOR] if NO_SECTOR in listed else []))
    ]


def _by_sector(sources: Sources, sql: str) -> dict[str, Fields]:
    return {sector_name(row): row for row in sources.store.query(sql)}


def sector_name(row: Fields) -> str:
    return SECTORS.get(str(row["sector"]), NO_SECTOR)


def company_health(sources: Sources) -> list[Row]:
    """Give each company's place, the state of our work on it and what the market says."""
    rows = sources.store.query(
        """
        WITH insiders AS (
            SELECT slug,
                   count(DISTINCT person) FILTER (WHERE trade_type = 'buy') AS buyers,
                   count(DISTINCT person) FILTER (WHERE trade_type = 'sale') AS sellers
            FROM insider_trades
            WHERE NOT planned AND NOT derivative AND trade_date >= ?
            GROUP BY slug
        ), overdue AS (
            SELECT slug, count(*) AS checks FROM check_dates
            WHERE status = 'open' AND date < ? GROUP BY slug
        ), days AS (
            SELECT slug, count(*) AS price_days FROM raw_prices GROUP BY slug
        ), gaps AS (
            SELECT slug, arg_max(missing, period_end) AS missing FROM fin_gaps GROUP BY slug
        )
        SELECT c.slug, c.name, i.sector, i.name AS industry_name, i.long_term_level, i.hype_level,
               s.held, s.score, s.coverage_pct, p.bet, r.view, r.last_review,
               coalesce(o.checks, 0) AS overdue_checks, g.missing, w.buyable, w.rule,
               w.displaceable, m.price_date, m.vs_sma200_pct, m.return_3m_pct,
               d.price_days,
               -- no trade ever on record: its insiders' trades reach us without amounts or not
               -- at all, so nobody knows whether one bought
               CASE WHEN c.slug IN (SELECT slug FROM raw_insider_trades)
                   THEN coalesce(n.buyers, 0) END AS buyers,
               CASE WHEN c.slug IN (SELECT slug FROM raw_insider_trades)
                   THEN coalesce(n.sellers, 0) END AS sellers,
               -- of the free float, or of all shares where Yahoo gives no float
               coalesce(h.pct_float, h.shares_short / f.market_cap_shares * 100) AS short_pct,
               CASE WHEN h.pct_float IS NOT NULL THEN 'float'
                   WHEN h.shares_short IS NOT NULL THEN 'shares' END AS short_of,
               h.settlement
        FROM companies AS c
        LEFT JOIN raw_industry_members AS im ON im.slug = c.slug
        LEFT JOIN raw_industries AS i ON i.key = im.industry
        LEFT JOIN scores AS s ON s.slug = c.slug
        LEFT JOIN profile AS p ON p.slug = c.slug
        LEFT JOIN research AS r ON r.slug = c.slug
        LEFT JOIN overdue AS o ON o.slug = c.slug
        LEFT JOIN gaps AS g ON g.slug = c.slug
        LEFT JOIN watchlist_standing AS w ON w.slug = c.slug
        LEFT JOIN price_signals AS m ON m.slug = c.slug
        LEFT JOIN insiders AS n ON n.slug = c.slug
        LEFT JOIN short_interest AS h ON h.slug = c.slug
        LEFT JOIN fin_ttm AS f ON f.slug = c.slug
        LEFT JOIN days AS d ON d.slug = c.slug
        ORDER BY c.name
        """,
        [sources.today - timedelta(days=INSIDER_DAYS), sources.today],
    )
    return [_health_row(r) for r in rows]


def _health_row(r: Fields) -> Row:
    return {
        "slug": r["slug"], "company": r["name"], "sector": sector_name(r),
        "industry_name": r["industry_name"], "held": r["held"],
        "small_bet": r["bet"] == SMALL_BET, "score": rounded(r, "score", 0),
        "coverage_pct": rounded(r, "coverage_pct", 0), "view": r["view"],
        "last_review": r["last_review"], "overdue_checks": r["overdue_checks"],
        "missing": "; ".join(str(item) for item in items(r["missing"])) or None,
        "price_date": r["price_date"], "buyable": r["buyable"], "leaving": r["rule"],
        "replaceable": r["displaceable"], "long_term_level": r["long_term_level"],
        "hype_level": r["hype_level"], "vs_sma200_pct": rounded(r, "vs_sma200_pct", 1),
        "return_3m_pct": rounded(r, "return_3m_pct", 1), "buyers": r["buyers"],
        "sellers": r["sellers"], "price_days": r["price_days"], "short_pct": _short_pct(r),
        "short_of": r["short_of"], "short_date": r["settlement"],
    }  # fmt: skip


def _short_pct(row: Fields) -> float | None:
    credible = (optional_number(row, "short_pct") or 0) >= SHORT_FLOOR
    return rounded(row, "short_pct", 1) if credible else None
