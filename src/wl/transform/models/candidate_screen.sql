MODEL (
    name marts.candidate_screen,
    kind VIEW
);

-- The bench's screen: one row per company that could join the watchlist, the peers of its
-- industries (raw_peers, not excluded) and the candidate files (raw_candidates). It stands
-- beside the decision score and never feeds it. Left out: a company on the list, one the owner
-- blocked, one dropped by its last look or retired within cooling_days.
--   relative_pct  its multiple against the industry's median, on the industry's metric. Read
--                 on the industry's basis (marts.peer_multiples) and on trailing figures, and
--                 the dearer of the two counts: an annual report from a peak year makes a
--                 company look cheap long after its profit fell. Without a trailing multiple
--                 there is none. A multiple at or below zero is the cheapest. multiple and
--                 peer_median are those of the reading that counts
--   buyable       the owner's broker offers it: what its candidate file says, else a guess from
--                 its market (buyable_checked is false), one of today's list or of `mics`
--   problem       why it is no candidate now, the first reason that applies; empty when it is
--                 one: on a market we follow, large enough, at least min_discount_pct below the
--                 median, profitable or with more cash than debt, no heavy debt, in an
--                 industry without a headwind or a hype peak and with room on the list
--   points        the discount in % (up to discount_cap) and points per step of the
--                 industry's trend and hype. Our judgement, untested, so it only orders who is
--                 looked at first
--   rank          its place among the candidates without a problem: the profitable ones first,
--                 then by points. The list is for value investing, and a low multiple of cash
--                 or sales says little about a company that earns nothing yet
--   industry_room   how many more companies its industry may have on the list
--   shortlisted   one of the first looks_per_round candidates without a look that still
--                 stands: younger than look_days, and its next results not out yet. At most
--                 outside_looks of them are companies the owner cannot buy yet
-- "Today" is the newest close in the store, as in marts.signals.
WITH peer_multiples AS (SELECT * FROM marts.peer_multiples),

limits AS (
    SELECT
        300e6 AS min_cap_eur,
        10.0 AS min_discount_pct,
        50.0 AS discount_cap,
        4.0 AS max_leverage,        -- net debt over EBITDA
        10.0 AS points_per_step,
        3 AS max_per_industry,      -- watchlist companies in one industry
        90 AS look_days,
        180 AS cooling_days,
        5 AS looks_per_round,
        2 AS outside_looks
),

today AS (
    SELECT max(date) AS day FROM main.raw_prices
),

pool AS (
    SELECT symbol, industry, name, 'peer' AS found_by
    FROM main.raw_peers
    WHERE excluded IS NULL

    UNION ALL

    SELECT c.symbol, c.industry, c.name, c.found_by
    FROM main.raw_candidates AS c
    WHERE NOT EXISTS (
        SELECT 1 FROM main.raw_peers AS p
        WHERE p.symbol = c.symbol AND p.industry = c.industry AND p.excluded IS NULL
    )
),

latest_look AS (
    SELECT c.symbol, c.key, c.buyable, l.date, l.verdict, l.next_results
    FROM main.raw_candidates AS c
    LEFT JOIN main.raw_candidate_looks AS l USING (key)
    QUALIFY row_number() OVER (PARTITION BY c.symbol ORDER BY l.date DESC NULLS LAST, c.key) = 1
),

medians AS (
    SELECT industry, median(value) AS on_basis, median(ttm) AS on_ttm
    FROM peer_multiples
    WHERE excluded IS NULL
    GROUP BY industry
),

members AS (
    SELECT m.industry, count(*) AS companies
    FROM main.raw_industry_members AS m
    JOIN main.companies AS c USING (slug)
    GROUP BY m.industry
),

figures AS (
    SELECT
        f.symbol, f.net_income, f.market_cap / x.eur_rate AS market_cap_eur,
        coalesce(f.cash, 0) - coalesce(f.debt, 0) AS net_cash,
        CASE WHEN f.ebitda > 0 THEN (coalesce(f.debt, 0) - coalesce(f.cash, 0)) / f.ebitda END
            AS leverage
    FROM main.raw_listing_figures AS f
    LEFT JOIN marts.fx_latest AS x ON x.quote = f.ccy
),

-- the market part of each symbol (DE for WID.DE, empty for a US listing), and what the owner's
-- controls say of it
markets AS (
    SELECT
        symbol,
        CASE WHEN contains(symbol, '.') THEN split_part(symbol, '.', -1) ELSE '' END AS market,
        market IN (SELECT value FROM main.raw_selection_names WHERE kind = 'market') AS offered,
        market IN (SELECT value FROM main.raw_selection_names WHERE kind = 'followed')
            AS followed
    FROM (SELECT DISTINCT symbol FROM pool)
),

-- on_basis is empty for a candidate that is no peer: it has trailing figures only
readings AS (
    SELECT
        p.symbol, p.industry, p.name, p.found_by, i.name AS industry_name, i.metric,
        i.long_term_level, i.hype_level,
        m.value AS basis_multiple, d.on_basis AS basis_median,
        t.value AS ttm_multiple, d.on_ttm AS ttm_median,
        CASE
            WHEN m.value <= 0 THEN -100.0
            WHEN d.on_basis > 0 THEN (m.value / d.on_basis - 1) * 100
        END AS basis_pct,
        CASE
            WHEN t.value <= 0 THEN -100.0
            WHEN d.on_ttm > 0 THEN (t.value / d.on_ttm - 1) * 100
        END AS ttm_pct
    FROM pool AS p
    LEFT JOIN main.raw_industries AS i ON i.key = p.industry
    LEFT JOIN peer_multiples AS m ON m.symbol = p.symbol AND m.industry = p.industry
    LEFT JOIN marts.listing_multiples AS t
        ON t.symbol = p.symbol AND t.basis = 'ttm' AND t.metric = i.metric
    LEFT JOIN medians AS d ON d.industry = p.industry
),

multiples AS (
    SELECT
        symbol, industry, name, found_by, industry_name, metric, long_term_level, hype_level,
        CASE WHEN basis_pct > ttm_pct THEN basis_multiple ELSE ttm_multiple END AS multiple,
        CASE WHEN basis_pct > ttm_pct THEN basis_median ELSE ttm_median END AS peer_median,
        CASE WHEN basis_pct > ttm_pct THEN basis_pct ELSE ttm_pct END AS relative_pct
    FROM readings
),

compared AS (
    SELECT
        m.*, f.market_cap_eur, f.net_income, f.net_cash, f.leverage,
        coalesce(b.companies, 0) AS industry_companies,
        l.max_per_industry - coalesce(b.companies, 0) AS industry_room,
        coalesce(k.buyable, a.offered) AS buyable, k.buyable IS NOT NULL AS buyable_checked,
        a.offered OR a.followed AS followed,
        coalesce((SELECT any_value(outside) FROM main.raw_selection), 0) AS outside_places,
        k.key, k.date AS looked, k.verdict AS look_verdict,
        k.date IS NOT NULL AND date_diff('day', k.date, y.day) < l.look_days
            AND coalesce(k.next_results > y.day, TRUE) AS look_stands
    FROM multiples AS m
    CROSS JOIN limits AS l
    CROSS JOIN today AS y
    JOIN markets AS a USING (symbol)
    LEFT JOIN figures AS f USING (symbol)
    LEFT JOIN members AS b ON b.industry = m.industry
    LEFT JOIN latest_look AS k ON k.symbol = m.symbol
    WHERE m.symbol NOT IN (SELECT yahoo FROM main.companies WHERE yahoo IS NOT NULL)
        AND m.symbol NOT IN (SELECT value FROM main.raw_selection_names WHERE kind = 'blocked')
        AND m.symbol NOT IN (
            SELECT r.yahoo FROM main.retired_companies AS r
            WHERE date_diff('day', r.retired_on, y.day) < l.cooling_days
        )
        AND NOT coalesce(
            k.verdict = 'drop' AND date_diff('day', k.date, y.day) < l.cooling_days, FALSE
        )
),

judged AS (
    SELECT
        c.*, coalesce(c.net_income > 0, FALSE) AS profitable,
        CASE
            WHEN c.industry_name IS NULL THEN 'its industry has no file'
            WHEN NOT c.followed THEN 'on a market we do not follow'
            WHEN NOT c.buyable AND c.outside_places = 0
                THEN 'you cannot buy it, and no place is kept for such companies'
            WHEN c.market_cap_eur IS NULL THEN 'no figures'
            WHEN c.market_cap_eur < l.min_cap_eur THEN 'too small'
            WHEN c.industry_room <= 0 THEN 'its industry is full'
            WHEN c.long_term_level IN ('headwind', 'strong_headwind')
                THEN 'its industry faces a headwind'
            WHEN c.hype_level = 'peak' THEN 'its industry is at a hype peak'
            WHEN c.relative_pct IS NULL THEN 'no multiple to compare'
            WHEN c.relative_pct > -l.min_discount_pct THEN 'not cheap against its peers'
            WHEN NOT (coalesce(c.net_income, 0) > 0 OR c.net_cash > 0)
                THEN 'neither profitable nor funded'
            WHEN c.metric <> 'pe' AND c.leverage > l.max_leverage THEN 'too much debt'
        END AS problem,
        least(l.discount_cap, -coalesce(c.relative_pct, 0))
        + l.points_per_step * (
            CASE c.long_term_level WHEN 'strong_tailwind' THEN 2 WHEN 'tailwind' THEN 1
                WHEN 'headwind' THEN -1 WHEN 'strong_headwind' THEN -2 ELSE 0 END
            + CASE c.hype_level WHEN 'washed_out' THEN 1 WHEN 'building' THEN -1
                WHEN 'peak' THEN -2 ELSE 0 END
        ) AS points
    FROM compared AS c
    CROSS JOIN limits AS l
),

-- a company that is a peer in two industries counts once, where it does best
once AS (
    SELECT *
    FROM judged
    QUALIFY row_number() OVER (
        PARTITION BY symbol ORDER BY problem IS NOT NULL, points DESC, industry
    ) = 1
),

ranked AS (
    SELECT
        *,
        CASE WHEN problem IS NULL THEN row_number() OVER (
            PARTITION BY problem IS NULL ORDER BY profitable DESC, points DESC, symbol
        ) END AS rank,
        problem IS NULL AND NOT look_stands AS waiting,
        row_number() OVER (
            PARTITION BY problem IS NULL AND NOT look_stands, buyable
            ORDER BY profitable DESC, points DESC, symbol
        ) AS turn_in_kind
    FROM once
),

queued AS (
    SELECT symbol, row_number() OVER (ORDER BY rank) AS turn
    FROM ranked
    CROSS JOIN limits AS l
    WHERE waiting AND (buyable OR turn_in_kind <= l.outside_looks)
)

SELECT
    r.symbol, r.name, r.key, r.industry, r.industry_name, r.found_by, r.buyable,
    r.buyable_checked, r.metric, r.multiple,
    r.peer_median, r.relative_pct, r.market_cap_eur, r.profitable,
    r.net_cash > 0 AS net_cash, r.leverage, r.long_term_level, r.hype_level,
    r.industry_companies, r.industry_room, r.looked, r.look_verdict, r.look_stands, r.problem, r.points, r.rank,
    coalesce(q.turn <= l.looks_per_round, FALSE) AS shortlisted
FROM ranked AS r
CROSS JOIN limits AS l
LEFT JOIN queued AS q USING (symbol)
