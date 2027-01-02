MODEL (
    name marts.peer_valuation,
    kind VIEW
);

-- Each watchlist company against its own industry, on the multiple the industry file names.
-- The peers' multiples come from marts.peer_multiples, on one basis per industry:
--   reported  the company is valued the same way: today's market cap (marts.valuation) over
--             the figures and net debt of its latest annual report; or on its trailing filings
--             when that report gives no share count, as before a spin-off, or only a loss
--   ttm       the company on a data source's raw trailing amounts too, trusted only when
--             that multiple is within ttm_tolerance of the one from its own reports,
--             since a source's EBITDA can follow other definitions (Yahoo's does for some)
-- price_cash (market cap over net cash) takes the company's own filed balance sheet on either
-- basis, and has no aggregated average to fall back on.
-- Excluded peers and losses do not count. A negative enterprise value (net cash above the
-- market cap) gives a negative multiple, the cheapest there is, for the company and its peers.
-- basis: 'peers' when the peer comparison is used; 'broad' when the aggregated industry
-- average (Damodaran, NYU Stern) stands in, compared with the company's own reported
-- multiple; NULL when neither is possible. relative_pct: how far the company sits above (+)
-- or below (-) the benchmark in use. average_relative_pct: how far it sits from the
-- aggregated average, on whichever basis; the peers part takes a peer reading only as far
-- as this one agrees with it.
WITH limits AS (
    SELECT
        3 AS min_peers,        -- as in peer_multiples
        0.25 AS ttm_tolerance  -- how far the trailing multiple may be from the report
),

metric_of AS (
    SELECT m.slug, i.key AS industry, i.name AS industry_name, i.metric,
        i.benchmark_industry, i.benchmark_region
    FROM main.raw_industry_members AS m
    JOIN main.companies AS c USING (slug)  -- a retired company stays a member, for its record
    JOIN main.raw_industries AS i ON i.key = m.industry
),

industry_basis AS (
    SELECT DISTINCT industry, peer_data FROM marts.peer_multiples
),

-- over the peers in the comparison (marts.peers_compared, which peer_sensitivity reads too)
peer_stats AS (
    SELECT
        industry,
        count(*) AS peers_used,
        median(value) AS peer_median,
        quantile_cont(value, 0.25) AS peer_low,
        quantile_cont(value, 0.75) AS peer_high
    FROM marts.peers_compared
    GROUP BY industry
),

benchmarks AS (
    SELECT
        m.slug, b.as_of AS benchmark_as_of, b.firms AS benchmark_firms,
        CASE m.metric
            WHEN 'ev_ebitda' THEN b.ev_ebitda WHEN 'pe' THEN b.pe WHEN 'ev_sales' THEN b.ev_sales
        END AS benchmark
    FROM metric_of AS m
    JOIN main.raw_industry_benchmarks AS b
        ON b.industry = m.benchmark_industry AND b.region = m.benchmark_region
),

latest_year AS (
    SELECT * FROM marts.fin_annual
    QUALIFY row_number() OVER (PARTITION BY slug ORDER BY period_end DESC) = 1
),

-- the company's own reported figures, on two bases: its latest annual report, for a company
-- that was already listed then (the report counts its shares), and its trailing filings; a data
-- source's trailing figures are not reported ones, so those companies keep their fiscal year
own_figures AS (
    SELECT
        v.slug, b.basis, v.market_cap,
        v.market_cap + CASE b.basis WHEN 'annual' THEN a.net_debt ELSE v.net_debt END
            AS enterprise_value,
        CASE WHEN b.basis = 'trailing' AND v.net_debt < 0 THEN -v.net_debt END AS net_cash,
        CASE WHEN b.basis = 'trailing' AND v.ttm_source = 'filed' THEN v.ebitda ELSE a.ebitda END
            AS ebitda,
        CASE WHEN b.basis = 'trailing' AND v.ttm_source = 'filed'
            THEN v.net_income ELSE a.net_income END AS net_income,
        CASE WHEN b.basis = 'trailing' AND v.ttm_source = 'filed' THEN v.revenue ELSE a.revenue END
            AS revenue
    FROM marts.valuation AS v
    CROSS JOIN (VALUES ('annual'), ('trailing')) AS b(basis)
    LEFT JOIN latest_year AS a USING (slug)
    WHERE b.basis = 'trailing' OR coalesce(a.shares_basic, a.shares_diluted) IS NOT NULL
),

own_multiples AS (
    SELECT
        m.slug, f.basis,
        CASE m.metric
            WHEN 'ev_ebitda' THEN CASE WHEN f.ebitda > 0 THEN f.enterprise_value / f.ebitda END
            WHEN 'pe' THEN CASE WHEN f.net_income > 0 THEN f.market_cap / f.net_income END
            WHEN 'ev_sales' THEN CASE WHEN f.revenue > 0 THEN f.enterprise_value / f.revenue END
            WHEN 'price_cash' THEN f.market_cap / f.net_cash
        END AS value
    FROM metric_of AS m
    JOIN own_figures AS f USING (slug)
),

-- the company's multiple on trailing figures, and on its own reported ones
company AS (
    SELECT
        m.*,
        t.value AS ttm,
        coalesce(y.value, r.value) AS reported,
        coalesce(b.peer_data, 'ttm') AS peer_data
    FROM metric_of AS m
    LEFT JOIN marts.listing_multiples AS t
        ON t.slug = m.slug AND t.basis = 'ttm' AND t.metric = m.metric
    LEFT JOIN own_multiples AS y ON y.slug = m.slug AND y.basis = 'annual'
    LEFT JOIN own_multiples AS r ON r.slug = m.slug AND r.basis = 'trailing'
    LEFT JOIN industry_basis AS b ON b.industry = m.industry
),

judged AS (
    SELECT
        c.*,
        (c.ttm / c.reported - 1) * 100 AS ttm_gap_pct,
        c.peer_data = 'reported' OR c.metric = 'price_cash'
            OR (c.reported <> 0 AND abs(c.ttm / c.reported - 1) <= l.ttm_tolerance)
            OR (c.reported IS NULL AND c.ttm IS NOT NULL) AS trusted,
        coalesce(s.peers_used, 0) AS peers_used, s.peer_median, s.peer_low, s.peer_high,
        b.benchmark, b.benchmark_as_of, b.benchmark_firms, l.min_peers
    FROM company AS c
    CROSS JOIN limits AS l
    LEFT JOIN peer_stats AS s ON s.industry = c.industry
    LEFT JOIN benchmarks AS b ON b.slug = c.slug
),

based AS (
    SELECT
        *,
        CASE
            -- a median below zero (most peers below their net cash) is no yardstick
            WHEN trusted AND peers_used >= min_peers AND peer_median > 0 THEN 'peers'
            WHEN benchmark > 0 AND coalesce(reported, ttm) IS NOT NULL THEN 'broad'
        END AS basis
    FROM judged
),

-- the company's multiple on the basis in use, and what it is compared with
compared AS (
    SELECT
        *,
        CASE
            WHEN basis = 'peers' AND (peer_data = 'reported' OR metric = 'price_cash')
                THEN reported
            WHEN basis = 'peers' THEN ttm
            ELSE coalesce(reported, ttm)
        END AS value,
        CASE basis WHEN 'peers' THEN peer_median WHEN 'broad' THEN benchmark END AS compared_with
    FROM based
)

SELECT
    slug, industry, industry_name, metric, peer_data, value,
    ttm, reported, ttm_gap_pct, trusted,
    peers_used, peer_median, peer_low, peer_high,
    benchmark_industry, benchmark_region, benchmark, benchmark_as_of, benchmark_firms, basis,
    (value / compared_with - 1) * 100 AS relative_pct,
    CASE WHEN benchmark > 0 THEN (value / benchmark - 1) * 100 END AS average_relative_pct
FROM compared
