MODEL (
    name marts.share_basis,
    kind VIEW
);

-- The factor that brings each fiscal year's share count onto today's share basis, so it can
-- be multiplied with prices that are adjusted for every later split (raw_prices_monthly).
-- A filed share count is on the basis of its filing day. An annual report restates the
-- years it shows, so after a split only the years older than those still carry the old
-- basis. The first restated year shows as a jump of about the split's ratio between two
-- consecutive fiscal years, around the split's date; the years before it take the ratio.
-- A split whose jump is not found (every year already restated, or no counts) changes nothing.
-- One after the newest annual report (marts.share_splits) is in no annual count yet, so every
-- year takes its ratio.
WITH fin_annual AS (SELECT * FROM marts.fin_annual),

share_splits AS (SELECT * FROM marts.share_splits),

limits AS (
    SELECT 1.35 AS jump_tolerance  -- the count may also change by this much for other reasons
),

counts AS (
    SELECT
        slug, period_end, shares_diluted,
        lag(shares_diluted) OVER (PARTITION BY slug ORDER BY period_end) AS previous
    FROM fin_annual
    WHERE shares_diluted > 0
),

restated AS (
    SELECT s.slug, s.date, s.ratio, min(c.period_end) AS first_restated
    FROM share_splits AS s
    JOIN counts AS c ON c.slug = s.slug
    CROSS JOIN limits AS l
    WHERE NOT s.after_annual_report
        AND c.shares_diluted / c.previous
            BETWEEN s.ratio / l.jump_tolerance AND s.ratio * l.jump_tolerance
        AND c.period_end BETWEEN s.date - INTERVAL 3 YEAR AND s.date + INTERVAL 18 MONTH
    GROUP BY s.slug, s.date, s.ratio
),

-- each split with the first fiscal year whose count knows of it, none for an unreported one
applied AS (
    SELECT slug, ratio, first_restated FROM restated
    UNION ALL
    SELECT slug, ratio, NULL AS first_restated FROM share_splits WHERE after_annual_report
)

SELECT
    f.slug,
    f.period_end,
    coalesce(
        product(a.ratio) FILTER (WHERE a.first_restated IS NULL OR f.period_end < a.first_restated),
        1.0
    ) AS basis_factor
FROM fin_annual AS f
LEFT JOIN applied AS a USING (slug)
GROUP BY f.slug, f.period_end
