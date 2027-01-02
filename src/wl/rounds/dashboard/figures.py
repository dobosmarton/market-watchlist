"""The dashboard's prices, valuation ratios, financials and what the owner holds."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from wl.rounds.values import BILLION, MILLION, items, optional_number, rounded

if TYPE_CHECKING:
    from wl.rounds.dashboard.sources import Sources
    from wl.rounds.values import Fields
    from wl.store import Row

PRICE_DAYS = 370  # a year of closes, so the 52-week range is on the chart
FIN_YEARS = 8
# the valuation ratios and the figure each divides by: within a TTM row, a ratio whose figure
# is not trailing is the fiscal year's, and the page says so
RATIO_FIGURES = {"P/E": "net_income", "EV/EBITDA": "ebitda", "FCF yield": "fcf"}


def prices(sources: Sources) -> list[Row]:
    rows = sources.store.query(
        "SELECT slug, date, close FROM raw_prices WHERE date >= ? ORDER BY slug, date",
        [sources.today - timedelta(days=PRICE_DAYS)],
    )
    return [{**r, "close": rounded(r, "close", 4)} for r in rows]


def valuation(sources: Sources) -> list[Row]:
    rows = sources.store.query("""
        SELECT v.*, t.ttm_figures, t.fiscal_year_end FROM valuation AS v
        LEFT JOIN fin_ttm AS t USING (slug) ORDER BY v.slug
    """)
    return [
        {
            "slug": v["slug"], "company": v["name"], "group": v["grp"],
            "quote_ccy": v["quote_ccy"], "reporting_ccy": v["reporting_ccy"],
            "price": rounded(v, "price"), "price_date": v["price_date"],
            "wk52_low": rounded(v, "wk52_low"), "wk52_high": rounded(v, "wk52_high"),
            "wk52_pos_pct": rounded(v, "wk52_pos", 1),
            "market_cap_eur_bn": billions(v, "market_cap_eur"),
            "pe": rounded(v, "pe_ttm", 1), "ev_ebitda": rounded(v, "ev_ebitda", 1),
            "fcf_yield_pct": rounded(v, "fcf_yield_pct", 1),
            "net_debt_ebitda": rounded(v, "net_debt_ebitda", 1),
            "op_margin_pct": rounded(v, "op_margin_pct", 1),
            "basis": v["basis"], "fin_period_end": v["fin_period_end"],
            "ttm_source": v["ttm_source"], "fiscal_year_ratios": _fiscal_year_ratios(v),
            "fiscal_year_end": v["fiscal_year_end"],
        }
        for v in rows
    ]  # fmt: skip


def _fiscal_year_ratios(valuation: Fields) -> str | None:
    """Name the ratios of a TTM row that still rest on the fiscal year."""
    if valuation["basis"] != "ttm":
        return None
    trailing = items(valuation["ttm_figures"])
    return ", ".join(ratio for ratio, figure in RATIO_FIGURES.items() if figure not in trailing)


def results_signals(sources: Sources) -> list[Row]:
    """Give the revenue and margin signals of the latest results.

    Where a measure has trailing figures only its trailing signal counts (none if within the
    limits), so a fiscal year's signal shows only for a measure that has nothing newer.
    """
    rows = sources.store.query("""
        WITH s AS (
            SELECT *, CASE WHEN kind LIKE 'revenue%' THEN 'revenue' ELSE 'margin' END AS measure
            FROM signals
            WHERE category = 'fundamental' AND regexp_matches(kind, '^(revenue|margin)_')
        )
        SELECT concat_ws('|', s.slug, s.measure, s.kind) AS key, s.slug,
               s.name AS company, s.measure, s.kind, s.date, s.title, s.value, s.source, s.held
        FROM s JOIN fundamental_signals AS f USING (slug)
        WHERE s.date = f.ttm_end
           OR (s.measure = 'revenue' AND f.ttm_revenue_change_pct IS NULL)
           OR (s.measure = 'margin' AND f.ttm_op_margin_change_pp IS NULL)
        ORDER BY s.held DESC, s.date DESC, s.name, s.measure DESC, s.kind
    """)
    return [{**r, "value": rounded(r, "value", 1)} for r in rows]


def financials(sources: Sources) -> list[Row]:
    rows = sources.store.query(
        """
        SELECT * FROM fin_annual
        QUALIFY row_number() OVER (PARTITION BY slug ORDER BY fiscal_year DESC) <= ?
        ORDER BY slug, fiscal_year
        """,
        [FIN_YEARS],
    )
    return [
        {
            "key": f"{f['slug']}|{f['fiscal_year']}", "slug": f["slug"],
            "fiscal_year": f["fiscal_year"], "period_end": f["period_end"], "ccy": f["ccy"],
            "revenue_m": _millions(f, "revenue"), "op_income_m": _millions(f, "op_income"),
            "net_income_m": _millions(f, "net_income"), "fcf_m": _millions(f, "fcf"),
            "op_margin_pct": rounded(f, "op_margin_pct", 1),
        }
        for f in rows
    ]  # fmt: skip


# ---------------------------------------------------------------- what the owner holds
def positions(sources: Sources) -> list[Row]:
    rows = sources.store.query("SELECT * FROM positions ORDER BY value_eur DESC NULLS LAST, slug")
    return [
        {
            "slug": p["slug"], "company": p["name"], "ccy": p["ccy"],
            "shares": rounded(p, "shares", 4), "avg_cost": rounded(p, "avg_cost", 4),
            "cost": rounded(p, "cost"), "price": rounded(p, "price"),
            "price_date": p["price_date"], "value": rounded(p, "value"), "gain": rounded(p, "gain"),
            "gain_pct": rounded(p, "gain_pct", 1), "cost_eur": rounded(p, "cost_eur"),
            "value_eur": rounded(p, "value_eur"), "gain_eur": rounded(p, "gain_eur"),
            "gain_eur_pct": rounded(p, "gain_eur_pct", 1),
            "weight_pct": rounded(p, "weight_pct", 1), "opened": p["opened"],
            "realised": rounded(p, "realised"), "realised_eur": rounded(p, "realised_eur"),
        }
        for p in rows
    ]  # fmt: skip


def trades(sources: Sources) -> list[Row]:
    """Give the owner's trades, keyed by their order in the file: broker ids stay at home."""
    return [
        {
            "key": f"{t['slug']}|{t['seq']}", "slug": t["slug"], "company": t["name"],
            "date": t["date"], "side": t["side"], "shares": rounded(t, "shares", 4),
            "price": rounded(t, "price", 4), "ccy": t["ccy"], "fee": rounded(t, "fee"),
            "shares_after": rounded(t, "shares_after", 4),
            "cost_basis": rounded(t, "cost_basis"), "realised": rounded(t, "realised"),
        }
        for t in sources.store.query("SELECT * FROM trades ORDER BY seq")
    ]  # fmt: skip


def position_signals(sources: Sources) -> list[Row]:
    return sources.store.query("""
        SELECT concat_ws('|', slug, date, kind) AS key, slug, name AS company, date, kind,
               title, value, standing, held
        FROM signals WHERE category = 'position' ORDER BY standing, date DESC, slug, kind
    """)


# ---------------------------------------------------------------- units
def billions(row: Fields, key: str, digits: int = 2) -> float | None:
    value = optional_number(row, key)
    return None if value is None else round(value / BILLION, digits)


def _millions(row: Fields, key: str) -> float | None:
    value = optional_number(row, key)
    return None if value is None else round(value / MILLION, 1)
