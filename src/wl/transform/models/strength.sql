MODEL (
    name marts.strength,
    kind VIEW
);

-- How safe each company's balance sheet is, and whether it hands shares back: one row per
-- company. The score's strength part grades these on fixed thresholds (marts.measured_parts).
--   net_debt, ebitda   marts.valuation's (trailing twelve months where filed interim reports
--                      allow, never a data source's: the score rests on filed figures), in the
--                      reporting currency (ccy); net_debt_ebitda is NULL without a positive
--                      EBITDA
--   interest_cover     the latest fiscal year's operating profit over its interest expense,
--                      NULL where none was filed (marts.strength_history)
--   share_growth_3y_pct  the share count's yearly growth over three years (marts.dilution)
WITH latest AS (
    SELECT slug, fiscal_year, ebitda, interest_cover FROM marts.strength_history WHERE latest
),

debt AS (
    SELECT
        v.slug, v.reporting_ccy, v.net_debt,
        CASE WHEN v.ttm_source = 'filed' THEN v.ebitda ELSE y.ebitda END AS ebitda
    FROM marts.valuation AS v
    LEFT JOIN latest AS y USING (slug)
)

SELECT
    c.slug, v.reporting_ccy AS ccy, v.net_debt, v.ebitda,
    CASE WHEN v.ebitda > 0 THEN v.net_debt / v.ebitda END AS net_debt_ebitda,
    y.fiscal_year, y.interest_cover,
    d.growth_3y_pct AS share_growth_3y_pct
FROM main.companies AS c
LEFT JOIN debt AS v USING (slug)
LEFT JOIN latest AS y USING (slug)
LEFT JOIN marts.dilution AS d USING (slug)
