MODEL (
    name marts.insider_trades,
    kind VIEW
);

-- One row per insider transaction, with what it was worth: value is shares x price in the
-- trade's currency, value_eur the same at the latest ECB rate. An amended filing (4/A)
-- restates some of the original's trades, so it replaces those: the original's lines by the same
-- person on the same trade date with the same code, in shares or derivatives alike, are left
-- out, and the kinds of trade the amendment does not mention stay.
-- joint: another person reported this very trade (a fund and the person behind it file one each),
-- told by the same day, code, shares, price and holding after it; the signals count it once.
WITH amended AS (
    SELECT DISTINCT slug, source, person, trade_date, code, derivative
    FROM main.raw_insider_trades
    WHERE amendment
)
SELECT
    t.slug,
    t.filed,
    t.trade_date,
    t.person,
    t.role,
    t.code,
    CASE t.code
        WHEN 'P' THEN 'buy'
        WHEN 'S' THEN 'sale'
        WHEN 'A' THEN 'award'
        WHEN 'M' THEN 'exercise'
        WHEN 'C' THEN 'conversion'
        WHEN 'F' THEN 'tax withholding'
        WHEN 'G' THEN 'gift'
        WHEN 'D' THEN 'sold back to the company'
        ELSE 'other'
    END AS trade_type,
    t.acquired,
    t.shares,
    t.price,
    t.ccy,
    t.shares * t.price AS value,
    t.shares * t.price / fx.eur_rate AS value_eur,
    t.owned_after,
    t.planned,
    t.derivative,
    t.amendment,
    coalesce(t.owned_after IS NOT NULL AND t.person <> min(t.person) OVER (
        PARTITION BY
            t.slug, t.source, t.trade_date, t.code, t.derivative, t.shares, t.price, t.owned_after
    ), FALSE) AS joint,
    t.security,
    t.id,
    t.url,
    t.source
FROM main.raw_insider_trades AS t
LEFT JOIN marts.fx_latest AS fx ON fx.quote = t.ccy
LEFT JOIN amended AS a
    ON a.slug = t.slug AND a.source = t.source AND a.person = t.person
    AND a.trade_date = t.trade_date AND a.code = t.code AND a.derivative = t.derivative
WHERE t.amendment OR a.person IS NULL
