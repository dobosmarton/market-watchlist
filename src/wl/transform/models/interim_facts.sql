MODEL (
    name marts.interim_facts,
    kind VIEW
);

-- A company's own interim figures, mapped to concepts: one row per company, concept and
-- period, from its 10-Qs or the interim periods typed in financials/<slug>.yaml (form
-- interim), in the reporting currency; the latest filing first, then its best tag (as in
-- marts.fin_annual_long). Flows run from the fiscal year's start (year to date), and a 10-Q
-- also gives the quarter alone and both a year earlier. Capital spending is one row, capex,
-- from marts.capital_spending. A data source's quarters are never here (marts.interim_ttm).
WITH best AS (
    SELECT f.slug, m.concept, m.kind, f.period_start, f.period_end, f.value
    FROM main.raw_facts AS f
    JOIN main.concept_map AS m ON m.tag = f.tag AND m.taxonomy IN (f.taxonomy, '*')
    JOIN main.companies AS c ON c.slug = f.slug
    WHERE (f.form LIKE '10-Q%' OR f.form = 'interim')
        AND m.kind IN ('flow', 'instant')  -- a cover page's count has no period
        AND m.concept NOT LIKE 'capex%'
        AND f.unit IN (c.reporting_ccy, 'shares', c.reporting_ccy || '/shares')
    QUALIFY row_number() OVER (
        PARTITION BY f.slug, m.concept, f.period_start, f.period_end
        ORDER BY f.filed DESC NULLS LAST, m.priority, f.value DESC
    ) = 1
)

SELECT slug, concept, kind, period_start, period_end, value
FROM best
UNION ALL
SELECT slug, 'capex' AS concept, 'flow' AS kind, period_start, period_end, capex AS value
FROM marts.capital_spending
WHERE basis = 'interim'
