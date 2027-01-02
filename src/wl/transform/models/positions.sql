MODEL (
    name marts.positions,
    kind VIEW
);

-- One row per company we hold shares of: what the open holding cost, what it is worth at
-- the latest close, and the gain, in the trading currency and in EUR. The EUR gain includes
-- the currency's move since each buy (cost at the buy-day rate, value at the latest rate).
-- weight_pct is the position's share of all open positions by EUR value. bet is
-- marts.strategies' (a small bet or a position), and capital_pct the cost's share of the capital
-- stated in trades.yaml, null without one: the size limits (marts.size_limits) go by it.
-- realised and realised_eur add up every sell so far, closed holdings included; realised_eur is
-- NULL when one of them has none.
WITH trades AS (SELECT * FROM marts.trades),

latest AS (
    SELECT * FROM trades
    QUALIFY row_number() OVER (PARTITION BY slug ORDER BY seq DESC) = 1
),
opened AS (
    SELECT t.slug, min(t.date) AS opened, max(t.date) AS last_trade
    FROM trades AS t
    JOIN latest AS l ON l.slug = t.slug AND l.holding = t.holding
    GROUP BY t.slug
),
sold AS (
    SELECT
        slug,
        coalesce(sum(realised), 0.0) AS realised,
        -- a sum passes over what it cannot count: one sell without it leaves the total unknown
        CASE
            WHEN bool_or(side = 'sell' AND realised_eur IS NULL) THEN NULL
            ELSE coalesce(sum(realised_eur), 0.0)
        END AS realised_eur
    FROM trades
    GROUP BY slug
),
valued AS (
    SELECT
        l.slug, l.name, l.ccy, l.shares_after AS shares,
        l.cost_basis AS cost, l.cost_basis_eur AS cost_eur,
        s.price, s.price_date,
        l.shares_after * s.price AS value,
        l.shares_after * s.price / fx.eur_rate AS value_eur,
        o.opened, o.last_trade,
        d.realised, d.realised_eur,
        r.bet
    FROM latest AS l
    JOIN opened AS o USING (slug)
    JOIN marts.strategies AS r USING (slug)
    JOIN sold AS d USING (slug)
    LEFT JOIN marts.price_stats AS s USING (slug)
    LEFT JOIN marts.fx_latest AS fx ON fx.quote = l.ccy
    WHERE l.shares_after > 0
)
SELECT
    slug, name, ccy, shares,
    cost / shares AS avg_cost,
    cost, price, price_date, value,
    value - cost AS gain,
    (value - cost) / nullif(cost, 0) * 100 AS gain_pct,
    cost_eur, value_eur,
    value_eur - cost_eur AS gain_eur,
    (value_eur - cost_eur) / nullif(cost_eur, 0) * 100 AS gain_eur_pct,
    value_eur / nullif(sum(value_eur) OVER (), 0) * 100 AS weight_pct,
    bet,
    cost_eur / (SELECT capital_eur FROM main.raw_capital) * 100 AS capital_pct,
    opened, last_trade, realised, realised_eur
FROM valued
