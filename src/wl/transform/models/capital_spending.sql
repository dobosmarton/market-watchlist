MODEL (
    name marts.capital_spending,
    kind VIEW
);

-- What each company spent on property, plant and equipment, software and other intangible
-- assets, in the reporting currency: one row per company, basis and period. Basis 'annual' is
-- the fiscal year of an annual report or a typed year (read by marts.fin_annual), 'interim' a
-- period of a 10-Q or a typed interim period (marts.interim_facts).
-- Worked out report by report, as the lines of two reports never add up: the newest report
-- that gives it counts, a typed correction before all, a typed year (no filing date) last.
-- Within a report:
--   property with software or other intangibles on lines of their own: their sum, whatever
--     the total says, since it can come from a note that counts other things
--   else the larger of the total and property alone: a total below it covers only a part
--   else the typed year's figure
WITH lines AS (
    SELECT
        f.slug, m.concept, m.priority, f.period_start, f.period_end, f.value, f.filed,
        coalesce(f.form LIKE '10-Q%' OR f.form = 'interim', FALSE) AS interim,
        coalesce(f.form = 'correction', FALSE) AS corrected
    FROM main.raw_facts AS f
    JOIN main.concept_map AS m ON m.tag = f.tag AND m.taxonomy IN (f.taxonomy, '*')
    JOIN main.companies AS c ON c.slug = f.slug
    WHERE m.concept LIKE 'capex%'
        AND f.period_start IS NOT NULL
        AND f.unit = c.reporting_ccy
),

reports AS (
    SELECT
        slug, interim, corrected, filed, period_end,
        -- a fiscal year is known by its end alone, as in marts.fin_annual_long
        CASE WHEN interim THEN period_start END AS period_start,
        arg_min(value, priority) FILTER (WHERE concept = 'capex_total') AS total,
        arg_min(value, priority) FILTER (WHERE concept = 'capex_ppe') AS property,
        arg_min(value, priority) FILTER (WHERE concept = 'capex_software') AS software,
        arg_min(value, priority) FILTER (WHERE concept = 'capex_intangibles') AS intangibles,
        arg_min(value, priority) FILTER (WHERE concept = 'capex') AS typed
    FROM lines
    WHERE interim OR date_diff('day', period_start, period_end) BETWEEN 330 AND 400
    GROUP BY ALL
),

spending AS (
    SELECT
        slug, interim, corrected, filed, period_start, period_end,
        CASE
            WHEN property IS NOT NULL AND coalesce(software, intangibles) IS NOT NULL
                THEN property + coalesce(software, 0) + coalesce(intangibles, 0)
            ELSE coalesce(greatest(total, property), typed)
        END AS capex
    FROM reports
)

SELECT
    slug,
    CASE WHEN interim THEN 'interim' ELSE 'annual' END AS basis,
    period_start,
    period_end,
    capex
FROM spending
WHERE capex IS NOT NULL
QUALIFY row_number() OVER (
    PARTITION BY slug, interim, period_start, period_end
    ORDER BY corrected DESC, filed DESC NULLS LAST
) = 1
