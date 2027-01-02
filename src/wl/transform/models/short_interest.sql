MODEL (
    name marts.short_interest,
    kind VIEW
);

-- Shares sold short (Yahoo, US listings; the exchanges report them twice a month for a
-- settlement date), one row per company: the newest settlement, with the change in the
-- shares sold short against the settlement before it. pct_float is a % of the float and
-- days_to_cover the shares short over the average daily volume; a settlement Yahoo gave as
-- the month before's has its shares only. first_seen is the day we first read the settlement.
-- A count more than implausible_factor times the one before, or less than that part of it, is a
-- fault in the source, so it gives no change. Never read by the decision score.
WITH limits AS (
    SELECT 10.0 AS implausible_factor
),
paired AS (
    SELECT
        slug,
        settlement,
        shares_short,
        pct_float,
        days_to_cover,
        source,
        first_seen,
        lag(settlement) OVER (PARTITION BY slug ORDER BY settlement) AS prior_settlement,
        lag(shares_short) OVER (PARTITION BY slug ORDER BY settlement) AS prior_shares_short
    FROM main.raw_short_interest
)
SELECT
    slug,
    settlement,
    shares_short,
    pct_float,
    days_to_cover,
    prior_settlement,
    prior_shares_short,
    CASE
        WHEN shares_short / nullif(prior_shares_short, 0)
            BETWEEN 1 / implausible_factor AND implausible_factor
            THEN (shares_short / prior_shares_short - 1) * 100
    END AS change_pct,
    first_seen,
    source
FROM paired
CROSS JOIN limits
QUALIFY row_number() OVER (PARTITION BY slug ORDER BY settlement DESC) = 1
