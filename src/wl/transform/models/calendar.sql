MODEL (
    name marts.calendar,
    kind VIEW
);

-- Dated events per company: results days, ex-dividend and dividend dates, and other dates
-- to watch.
-- source research: our notes (research/<slug>.yaml), often confirmed by the company.
-- source yahoo: Yahoo Finance's dates, estimates until the company confirms them; its past
-- results dates are the days each company reported.
-- Two dates of the same kind within `same_event_days` of each other, one ours and one Yahoo's,
-- are one event. Ours stands when the company confirmed it. An estimate of ours gives way to
-- Yahoo's date, which moves when the company's plans do, and lends it its title.
WITH limits AS (
    SELECT 45 AS same_event_days
),

-- each date of ours with each of Yahoo's for the same event, by days_apart
pairs AS (
    SELECT
        y.slug, y.kind, y.date AS yahoo_date, o.date AS our_date, o.title, o.confirmed,
        abs(date_diff('day', o.date, y.date)) AS days_apart
    FROM main.raw_calendar AS y
    JOIN main.raw_calendar AS o USING (slug, kind)
    CROSS JOIN limits
    WHERE y.source = 'yahoo' AND o.source = 'research'
        AND abs(date_diff('day', o.date, y.date)) <= same_event_days
),

-- Yahoo's dates that have one of ours: whether a confirmed one stands in its place, else the
-- title of our nearest estimate
yahoo_paired AS (
    SELECT
        slug, kind, yahoo_date AS date, bool_or(confirmed) AS replaced,
        arg_min(title, days_apart) AS our_title
    FROM pairs
    GROUP BY slug, kind, yahoo_date
),

our_estimates_replaced AS (
    SELECT DISTINCT slug, kind, our_date AS date
    FROM pairs
    WHERE NOT confirmed
)

SELECT
    e.slug,
    c.name,
    e.date,
    e.kind,
    coalesce(y.our_title, e.title) AS title,
    e.confirmed,
    e.source,
    e.url
FROM main.raw_calendar AS e
JOIN main.companies AS c USING (slug)
LEFT JOIN yahoo_paired AS y
    ON e.source = 'yahoo' AND y.slug = e.slug AND y.kind = e.kind AND y.date = e.date
LEFT JOIN our_estimates_replaced AS o
    ON e.source = 'research' AND NOT e.confirmed
        AND o.slug = e.slug AND o.kind = e.kind AND o.date = e.date
WHERE NOT coalesce(y.replaced, FALSE) AND o.slug IS NULL
