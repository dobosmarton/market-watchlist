MODEL (
    name marts.share_splits,
    kind VIEW
);

-- The splits that changed each company's share count, and whether its reports know of them.
-- A data source lists distributions (a spin-off, a stock dividend) as splits too; a ratio
-- closer to 1 than share_split_ratio is one of those, and changes no count.
--   after_annual_report  the split came after the newest annual report, so every fiscal
--                        year's filed count is still on the old basis
--   after_any_report     it came after the newest report of any kind
-- A typed report has no filing date and counts as out report_lag_days after its year end, as
-- in marts.annual_reports.
WITH limits AS (
    SELECT
        1.3 AS share_split_ratio,  -- as in valuation_history
        90 AS report_lag_days
),

reports AS (
    SELECT
        f.slug,
        coalesce(f.form LIKE '10-Q%' OR f.form = 'interim', FALSE) AS interim,
        coalesce(f.filed, f.period_end + l.report_lag_days * INTERVAL 1 DAY) AS out_on
    FROM main.raw_facts AS f
    CROSS JOIN limits AS l
),

newest AS (
    SELECT
        slug,
        max(out_on) FILTER (WHERE NOT interim) AS annual_report,
        max(out_on) AS any_report
    FROM reports
    GROUP BY slug
)

SELECT
    s.slug, s.date, s.ratio,
    coalesce(s.date > n.annual_report, FALSE) AS after_annual_report,
    coalesce(s.date > n.any_report, FALSE) AS after_any_report
FROM main.raw_splits AS s
CROSS JOIN limits AS l
LEFT JOIN newest AS n USING (slug)
WHERE s.ratio >= l.share_split_ratio OR s.ratio <= 1 / l.share_split_ratio
