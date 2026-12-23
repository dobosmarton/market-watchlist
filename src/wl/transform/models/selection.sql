MODEL (
    name marts.selection,
    kind VIEW
);

-- What the watchlist would change now: one row per company that would leave (change retired)
-- or join (added), in the order it is carried out. `wl select --apply` does the rows without a
-- held_back. The decision score never reads this.
--   leaving   every company that meets a rule of marts.watchlist_standing
--   joining   every candidate of marts.candidate_screen without a problem whose standing look
--             says promote, with a second opinion that agrees
--   replaces  past the target size a new company takes the place of the weakest company that
--             may be displaced (weakened before mixed, then the lowest average score), which
--             leaves in the same go (rule displaced). With none, the list grows, up to max.
--   outside   a company the owner cannot buy yet (buyable is false) has places of its own,
--             `outside` of them: it neither counts towards the list's size nor takes the place
--             of another, and it queues behind every company the owner can buy
--   held_back why a row waits: held or pinned, a round's or a month's limit, the list's size
-- The limits per round count what the selection already did in the last round_days (its own
-- record, selection_log; the owner's own changes, rule owner, never count).
WITH watchlist_standing AS (SELECT * FROM marts.watchlist_standing),

limits AS (
    SELECT
        2 AS adds_per_round,
        2 AS retirements_per_round,
        4 AS adds_per_month,
        4 AS round_days         -- changes this close together belong to one round
),

today AS (
    SELECT max(date) AS day FROM main.raw_prices
),

sizes AS (
    SELECT
        (SELECT count(*) FROM main.companies WHERE buyable) AS listed,
        (SELECT count(*) FROM main.companies WHERE NOT buyable) AS outside,
        coalesce((SELECT any_value(outside) FROM main.raw_selection), 0) AS outside_max,
        coalesce((SELECT any_value(target) FROM main.raw_selection), 0) AS target,
        coalesce((SELECT any_value(min) FROM main.raw_selection), 0) AS min_size,
        coalesce((SELECT any_value(max) FROM main.raw_selection), 0) AS max_size
),

done AS (
    SELECT
        count(*) FILTER (WHERE g.change = 'added'
            AND date_diff('day', g.date, y.day) < l.round_days) AS round_adds,
        count(*) FILTER (WHERE g.change = 'retired'
            AND date_diff('day', g.date, y.day) < l.round_days) AS round_retirements,
        count(*) FILTER (WHERE g.change = 'added'
            AND date_trunc('month', g.date) = date_trunc('month', y.day)) AS month_adds
    FROM today AS y
    CROSS JOIN limits AS l
    LEFT JOIN main.selection_log AS g ON g.rule <> 'owner'
),

room AS (
    SELECT
        s.*,
        greatest(0, l.retirements_per_round - d.round_retirements) AS retirements,
        greatest(0, l.adds_per_round - d.round_adds) AS adds_round,
        greatest(0, l.adds_per_month - d.month_adds) AS adds_month
    FROM sizes AS s
    CROSS JOIN done AS d
    CROSS JOIN limits AS l
),

-- ---------------------------------------------------------------- leaving by a rule
due AS (
    SELECT
        s.slug, s.name, s.buyable, s.rule, s.reason, s.protected,
        CASE WHEN s.protected IS NULL THEN row_number() OVER (
            PARTITION BY s.protected IS NULL
            ORDER BY s.rule = 'drastic_change' DESC, s.avg_score NULLS LAST, s.slug
        ) END AS turn,
        -- how many the owner can buy have left by then: only they count towards the size
        count(*) FILTER (WHERE s.buyable AND s.protected IS NULL) OVER (
            ORDER BY s.protected IS NOT NULL, s.rule = 'drastic_change' DESC,
                s.avg_score NULLS LAST, s.slug
            ROWS UNBOUNDED PRECEDING
        ) AS gone
    FROM watchlist_standing AS s
    WHERE s.rule IS NOT NULL
),

leaving AS (
    SELECT
        d.*,
        CASE
            WHEN d.protected = 'held' THEN 'you hold it, so it is your call'
            WHEN d.protected = 'pinned' THEN 'you pinned it'
            WHEN d.turn > r.retirements THEN 'the most that may leave in one round is reached'
            WHEN d.buyable AND r.listed - d.gone < r.min_size
                THEN 'the list is at its smallest size'
        END AS held_back
    FROM due AS d
    CROSS JOIN room AS r
),

after AS (
    SELECT
        r.listed - count(l.slug) FILTER (WHERE l.buyable) AS size,
        r.outside - count(l.slug) FILTER (WHERE NOT l.buyable) AS outside,
        r.retirements - count(l.slug) AS retirements_left
    FROM room AS r
    LEFT JOIN leaving AS l ON l.held_back IS NULL
    GROUP BY r.listed, r.outside, r.retirements
),

-- ---------------------------------------------------------------- joining
looks AS (
    SELECT * FROM main.raw_candidate_looks
    QUALIFY row_number() OVER (PARTITION BY key ORDER BY date DESC) = 1
),

agreed AS (
    SELECT
        c.key, s.symbol, s.name, s.buyable, s.industry_name, k.case_for, s.rank,
        s.industry_room,
        row_number() OVER (PARTITION BY s.industry ORDER BY s.buyable DESC, s.rank)
            AS industry_turn
    FROM marts.candidate_screen AS s
    JOIN main.raw_candidates AS c ON c.symbol = s.symbol AND c.key = s.key
    JOIN looks AS k ON k.key = c.key
    WHERE s.problem IS NULL AND s.look_stands AND k.verdict = 'promote' AND k.second_agrees
        AND c.has_entry AND s.buyable_checked
),

ready AS (
    SELECT
        a.*,
        row_number() OVER (ORDER BY a.buyable DESC, a.rank) AS turn,
        row_number() OVER (PARTITION BY a.buyable ORDER BY a.rank) AS turn_in_kind
    FROM agreed AS a
    WHERE a.industry_turn <= a.industry_room
),

weakest AS (
    SELECT
        slug, name, view,
        row_number() OVER (ORDER BY view = 'weakened' DESC, avg_score NULLS LAST, slug) AS place
    FROM watchlist_standing
    WHERE displaceable AND buyable
),

-- past the target each new company looks for a place: over is its number in that queue
queued AS (
    SELECT y.*, y.turn - greatest(0, r.target - f.size) AS over
    FROM ready AS y
    CROSS JOIN room AS r
    CROSS JOIN after AS f
),

placed AS (
    SELECT
        q.*, w.slug AS replaces, w.name AS replaced_name, w.view AS replaced_view,
        CASE
            WHEN q.turn > r.adds_round THEN 'the most that may join in one round is reached'
            WHEN q.turn > r.adds_month THEN 'the most that may join in one month is reached'
        END AS too_many,
        (SELECT count(*) FROM weakest AS v WHERE v.place <= f.retirements_left) AS displaceable,
        greatest(f.size, r.target) AS full_size, r.max_size,
        r.outside_max - f.outside AS outside_room
    FROM queued AS q
    CROSS JOIN room AS r
    CROSS JOIN after AS f
    LEFT JOIN weakest AS w
        ON q.buyable AND w.place = q.over AND w.place <= f.retirements_left
),

joining AS (
    SELECT
        *,
        coalesce(
            too_many,
            CASE WHEN NOT buyable AND turn_in_kind > outside_room
                THEN 'every place for companies you cannot buy yet is taken' END,
            CASE WHEN buyable AND replaces IS NULL AND over > 0
                AND full_size + over - displaceable > max_size
                THEN 'the list is full and no company may be displaced' END
        ) AS held_back
    FROM placed
)

SELECT
    'retired' AS change, slug AS key, name, buyable, rule, reason,
    CAST(NULL AS VARCHAR) AS replaces, held_back, 1000 + coalesce(turn, 999) AS seq
FROM leaving

UNION ALL

SELECT 'added', key, name, buyable, 'candidate', case_for, replaces, held_back, turn
FROM joining

UNION ALL

SELECT
    'retired', replaces, replaced_name, TRUE, 'displaced',
    printf('%s takes its place: the list is full and its own view is %s', name, replaced_view),
    CAST(NULL AS VARCHAR), held_back, turn
FROM joining
WHERE replaces IS NOT NULL AND held_back IS NULL
