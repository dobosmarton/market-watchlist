MODEL (
    name marts.check_dates,
    kind VIEW
);

-- When each check of a company on the list is answered, one row per check: the one place that
-- works it out.
-- answered_by: 'results' for a check that names a period (results_for, the period's last day),
-- 'day' for one with a fixed day (due), empty for one that waits for news nobody can date.
-- date: for results, the company's first results day in marts.calendar after the period's end,
-- within results_within_days of it. Results days that follow within slipped_within_days of
-- that one are the same report, moved: Yahoo's passed estimate stays in the store when the date
-- slips, so the latest of them counts. Empty while the calendar holds no such day.
-- estimated: whether the company has yet to confirm the date; empty without a date.
WITH limits AS (
    SELECT
        120 AS results_within_days,
        30 AS slipped_within_days
),

results_days AS (
    SELECT slug, date, bool_or(confirmed) AS confirmed
    FROM marts.calendar
    WHERE kind = 'results'
    GROUP BY slug, date
),

periods AS (
    SELECT DISTINCT slug, results_for FROM main.raw_checks WHERE results_for IS NOT NULL
),

first_days AS (
    SELECT p.slug, p.results_for, min(d.date) AS first_day
    FROM periods AS p
    JOIN results_days AS d USING (slug)
    CROSS JOIN limits AS l
    WHERE date_diff('day', p.results_for, d.date) BETWEEN 1 AND l.results_within_days
    GROUP BY p.slug, p.results_for
),

reports AS (
    SELECT
        f.slug, f.results_for, max(d.date) AS date, arg_max(d.confirmed, d.date) AS confirmed
    FROM first_days AS f
    JOIN results_days AS d USING (slug)
    CROSS JOIN limits AS l
    WHERE date_diff('day', f.first_day, d.date) BETWEEN 0 AND l.slipped_within_days
    GROUP BY f.slug, f.results_for
)

SELECT
    k.slug, k.id, k.question, k.status, k.added, k.judged, k.result, k.results_for,
    coalesce(k.due, r.date) AS date,
    CASE
        WHEN k.due IS NOT NULL THEN 'day'
        WHEN k.results_for IS NOT NULL THEN 'results'
    END AS answered_by,
    CASE WHEN k.due IS NOT NULL THEN FALSE ELSE NOT r.confirmed END AS estimated
FROM main.raw_checks AS k
JOIN main.companies AS c USING (slug)
LEFT JOIN reports AS r ON r.slug = k.slug AND r.results_for = k.results_for
