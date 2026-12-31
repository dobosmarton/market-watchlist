MODEL (
    name marts.verdict_changes,
    kind VIEW
);

-- One row per company and logged day whose verdict differs from that of the day logged before
-- it (score_log), where both days have a verdict: a verdict that crossed a line, such as hold
-- to buy or sell to hold. It is read from the logs, never stored.
-- moved_part and moved_points: the part that moved the score most between the two days, and
-- by how many score points (signed), from each part's points on each day
-- (marts.score_fragility); a part absent on one of the two days counts 0 that day.
-- cause: whose change it was, from what each step of the refreshes in between did to the score
-- (score_steps): the cause of the last step that brought in the new verdict, which can be one
-- that moved a gate or the buy line and not the score. NULL for a crossing older than those
-- steps. largest_cause: the cause with the most points towards the new verdict, NULL when the
-- score moved the other way. because: the two in words. causes: every cause's points, largest
-- first, and a buy or sell line or a gate that changed.
-- review_wanted: whether the crossing asks for a bear-case review (raw_challenges). It does
-- when the company or its price brought it in or gave it the most points, and when the cause
-- is not known; a change of our data or rules, or of its peers, says nothing new about it.
WITH known_causes AS (
    SELECT * FROM (VALUES
        ('company', 'the company', TRUE),
        ('price', 'its price', TRUE),
        ('figures', 'figures added or corrected for past periods', FALSE),
        ('peers', 'its peers', FALSE),
        ('industry', 'our industry file', FALSE),
        ('trade', 'our own trades', FALSE),
        ('rules', 'a change of the score''s rules', FALSE),
        ('untraced', 'a change we did not trace', TRUE)
    ) AS t(cause, words, review)
),

ranks AS (
    SELECT * FROM (VALUES ('sell', 0), ('hold', 1), ('buy', 2)) AS t(verdict, place)
),

logged AS (
    SELECT
        slug, as_of, score, verdict, gate, buy_from, sell_to, logged_at,
        lag(as_of) OVER w AS before_as_of,
        lag(score) OVER w AS before_score,
        lag(verdict) OVER w AS before_verdict,
        lag(gate) OVER w AS before_gate,
        lag(buy_from) OVER w AS before_buy_from,
        lag(sell_to) OVER w AS before_sell_to,
        lag(logged_at) OVER w AS before_logged_at
    FROM main.score_log
    WINDOW w AS (PARTITION BY slug ORDER BY as_of)
),

-- towards: 1 for a crossing up (hold to buy), -1 for one down
crossings AS (
    SELECT l.*, CASE WHEN a.place > b.place THEN 1 ELSE -1 END AS towards
    FROM logged AS l
    JOIN ranks AS a ON a.verdict = l.verdict
    JOIN ranks AS b ON b.verdict = l.before_verdict
    WHERE l.verdict <> l.before_verdict
),

-- each part's points on the day of the crossing less its points on the day before
moves AS (
    SELECT
        c.slug, c.as_of, f.part,
        sum(CASE WHEN f.as_of = c.as_of THEN f.points ELSE -f.points END) AS points
    FROM crossings AS c
    JOIN marts.score_fragility AS f ON f.slug = c.slug AND f.as_of IN (c.as_of, c.before_as_of)
    GROUP BY c.slug, c.as_of, f.part
),

largest_part AS (
    SELECT slug, as_of, part AS moved_part, points AS moved_points
    FROM moves
    QUALIFY row_number() OVER (PARTITION BY slug, as_of ORDER BY abs(points) DESC, part) = 1
),

-- what the refreshes did after the day before was logged, up to the log of the crossing
steps AS (
    SELECT
        c.slug, c.as_of, s.run_at, s.seq, s.cause, s.score_after - s.score_before AS points,
        s.verdict_after = c.verdict AND s.verdict_before IS DISTINCT FROM c.verdict AS brings_it_in
    FROM crossings AS c
    JOIN main.score_steps AS s
        ON s.slug = c.slug AND s.logged_at > c.before_logged_at AND s.logged_at <= c.logged_at
),

deciding_step AS (
    SELECT slug, as_of, cause
    FROM steps
    WHERE brings_it_in
    QUALIFY row_number() OVER (PARTITION BY slug, as_of ORDER BY run_at DESC, seq DESC) = 1
),

points_by_cause AS (
    SELECT slug, as_of, cause, sum(points) AS points
    FROM steps
    GROUP BY slug, as_of, cause
),

leading_cause AS (
    SELECT t.slug, t.as_of, t.cause
    FROM points_by_cause AS t
    JOIN crossings AS c USING (slug, as_of)
    WHERE t.points * c.towards > 0 AND (c.score - c.before_score) * c.towards > 0
    QUALIFY row_number() OVER (
        PARTITION BY t.slug, t.as_of ORDER BY abs(t.points) DESC, t.cause
    ) = 1
),

-- a cause whose points round to nothing is left out
causes_in_words AS (
    SELECT
        slug, as_of,
        string_agg(printf('%s %+.1f', cause, points), ', ' ORDER BY abs(points) DESC, cause)
            AS points
    FROM points_by_cause
    WHERE abs(points) >= 0.05
    GROUP BY slug, as_of
)

SELECT
    c.slug, c.as_of, c.before_as_of, c.before_verdict, c.verdict, c.before_score, c.score,
    m.moved_part, m.moved_points,
    deciding.cause, leading.cause AS largest_cause,
    deciding.words || CASE WHEN leading.cause <> deciding.cause
        THEN ', with most points from ' || leading.words ELSE '' END AS because,
    CASE WHEN deciding.cause IS NOT NULL THEN
        coalesce(w.points, 'no points')
        || CASE WHEN c.buy_from <> c.before_buy_from
            THEN printf('; buy line %.0f to %.0f', c.before_buy_from, c.buy_from) ELSE '' END
        || CASE WHEN c.sell_to <> c.before_sell_to
            THEN printf('; sell line %.0f to %.0f', c.before_sell_to, c.sell_to) ELSE '' END
        || CASE
            WHEN c.gate IS NOT DISTINCT FROM c.before_gate THEN ''
            WHEN c.gate IS NULL THEN '; no longer held back: ' || c.before_gate
            ELSE '; held back: ' || c.gate
        END
    END AS causes,
    deciding.cause IS NULL OR deciding.review OR coalesce(leading.review, FALSE) AS review_wanted
FROM crossings AS c
LEFT JOIN largest_part AS m USING (slug, as_of)
LEFT JOIN deciding_step AS d USING (slug, as_of)
LEFT JOIN leading_cause AS l USING (slug, as_of)
LEFT JOIN causes_in_words AS w USING (slug, as_of)
LEFT JOIN known_causes AS deciding ON deciding.cause = d.cause
LEFT JOIN known_causes AS leading ON leading.cause = l.cause
