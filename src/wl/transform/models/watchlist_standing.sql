MODEL (
    name marts.watchlist_standing,
    kind VIEW
);

-- How firmly each watchlist company holds its place: one row per company. A low score alone
-- never costs a company its place, since a good business at a high price is what a watchlist
-- waits for; what counts is its thesis (the reviews and checks of our research).
--   since            the day it joined: the selection's own record (selection_log), else its
--                    first review or first logged score
--   weakened_since   the first of the reviews in a row that left its view weakened
--   reports_since, passed_since   its results days, and the checks it passed, since then
--   headwind_since   the first day in a row its industry was logged at a strong headwind
--   rule             the rule it meets for leaving, if any:
--                      drastic_change    the review that set its view marks an exit, and a
--                                        second opinion agrees; no minimum time on the list
--                      does_not_perform  weakened for lasting_days, across min_reports results
--                                        days, with no check passed
--                      industry          its industry at a strong headwind for lasting_days,
--                                        and its own view not strengthened
--   displaceable     no rule, but its view is weakened or mixed, so a better candidate may
--                    take its place
--   buyable          the owner's broker offers it (its watchlist entry)
--   protected        held or pinned: it stays, whatever the rule
-- "Today" is the newest close in the store, as in marts.signals.
WITH limits AS (
    SELECT
        180 AS min_days,       -- a company gets this long before a slow rule applies
        180 AS lasting_days,
        2 AS min_reports,
        90 AS score_days,
        -2.0 AS strong_headwind  -- its points in score_parts
),

today AS (
    SELECT max(date) AS day FROM main.raw_prices
),

joined AS (
    SELECT slug, max(date) AS date
    FROM main.selection_log
    WHERE change = 'added'
    GROUP BY slug
),

first_seen AS (
    SELECT slug, min(date) AS date
    FROM (
        SELECT slug, date FROM main.raw_reviews
        UNION ALL
        SELECT slug, as_of FROM main.score_log
    )
    GROUP BY slug
),

moved AS (
    SELECT slug, date, change, exit_kind, exit_note, exit_agreed
    FROM main.raw_reviews
    WHERE change IN ('strengthened', 'weakened', 'mixed')
),

latest AS (
    SELECT * FROM moved
    QUALIFY row_number() OVER (PARTITION BY slug ORDER BY date DESC) = 1
),

weakened AS (
    SELECT m.slug, min(m.date) AS since
    FROM moved AS m
    WHERE m.change = 'weakened' AND NOT EXISTS (
        SELECT 1 FROM moved AS o
        WHERE o.slug = m.slug AND o.date > m.date AND o.change <> 'weakened'
    )
    GROUP BY m.slug
),

headwind AS (
    SELECT p.slug, min(p.as_of) AS since
    FROM main.score_part_log AS p
    CROSS JOIN limits AS l
    WHERE p.part = 'long_term' AND p.score <= l.strong_headwind AND NOT EXISTS (
        SELECT 1 FROM main.score_part_log AS o
        WHERE o.slug = p.slug AND o.part = 'long_term' AND o.as_of > p.as_of
            AND o.score > l.strong_headwind
    )
    GROUP BY p.slug
),

averages AS (
    SELECT s.slug, avg(s.score) AS avg_score
    FROM main.score_log AS s
    CROSS JOIN limits AS l
    CROSS JOIN today AS y
    WHERE date_diff('day', s.as_of, y.day) < l.score_days
    GROUP BY s.slug
),

facts AS (
    SELECT
        c.slug, c.name, c.buyable, m.industry, i.name AS industry_name, i.long_term_level,
        coalesce(j.date, f.date) AS since,
        coalesce(date_diff('day', coalesce(j.date, f.date), y.day), 0) AS days_on_list,
        coalesce(v.change, 'open') AS view,
        w.since AS weakened_since,
        coalesce(date_diff('day', w.since, y.day), 0) AS weakened_days,
        (
            SELECT count(DISTINCT e.date) FROM marts.calendar AS e
            WHERE e.slug = c.slug AND e.kind = 'results' AND e.date > w.since
                AND e.date <= y.day
        ) AS reports_since,
        (
            SELECT count(*) FROM main.raw_checks AS k
            WHERE k.slug = c.slug AND k.status = 'passed' AND k.judged > w.since
        ) AS passed_since,
        CASE WHEN i.long_term_level = 'strong_headwind' THEN h.since END AS headwind_since,
        a.avg_score,
        v.exit_kind, v.exit_note, coalesce(v.exit_agreed, FALSE) AS exit_agreed,
        CASE
            WHEN c.slug IN (SELECT slug FROM marts.positions) THEN 'held'
            WHEN c.slug IN (SELECT value FROM main.raw_selection_names WHERE kind = 'pinned')
                THEN 'pinned'
        END AS protected,
        y.day AS today
    FROM main.companies AS c
    CROSS JOIN today AS y
    LEFT JOIN joined AS j USING (slug)
    LEFT JOIN first_seen AS f USING (slug)
    LEFT JOIN latest AS v USING (slug)
    LEFT JOIN weakened AS w USING (slug)
    LEFT JOIN headwind AS h USING (slug)
    LEFT JOIN averages AS a USING (slug)
    LEFT JOIN main.raw_industry_members AS m USING (slug)
    LEFT JOIN main.raw_industries AS i ON i.key = m.industry
),

ruled AS (
    SELECT
        f.*,
        CASE
            WHEN f.exit_kind IS NOT NULL AND f.exit_agreed THEN 'drastic_change'
            WHEN f.days_on_list < l.min_days THEN NULL
            WHEN f.weakened_days >= l.lasting_days AND f.reports_since >= l.min_reports
                AND f.passed_since = 0 THEN 'does_not_perform'
            WHEN date_diff('day', f.headwind_since, f.today) >= l.lasting_days
                AND f.view <> 'strengthened' THEN 'industry'
        END AS rule,
        f.days_on_list >= l.min_days AND f.view IN ('weakened', 'mixed') AS replaceable
    FROM facts AS f
    CROSS JOIN limits AS l
)

SELECT
    slug, name, buyable, industry, since, days_on_list, view, weakened_since, reports_since,
    passed_since, headwind_since, avg_score, protected, rule,
    CASE rule
        WHEN 'drastic_change'
            THEN upper(replace(exit_kind, '_', ' ')[1]) || replace(exit_kind, '_', ' ')[2:]
                || ': ' || exit_note
        WHEN 'does_not_perform' THEN printf(
            'Its thesis has been weakened since %s, through %d results reports and without one '
            || 'check passed', strftime(weakened_since, '%-d %b %Y'), reports_since)
        WHEN 'industry' THEN printf(
            '%s has faced a strong headwind since %s, and its own thesis is not strengthened',
            industry_name, strftime(headwind_since, '%-d %b %Y'))
    END AS reason,
    rule IS NULL AND protected IS NULL AND replaceable AS displaceable
FROM ruled
