MODEL (
    name marts.latest_verdict_changes,
    kind VIEW
);

-- Each company's latest verdict change (marts.verdict_changes) and the bear-case review that
-- answers it (raw_challenges): the latest one, from the day of the change on, that argued
-- against the verdict it brought. A review of the verdict before answers nothing.
-- reviewed, outcome, note: that review's day, finding and reasons, NULL while none answers it.
SELECT v.*, c.date AS reviewed, c.outcome, c.note
FROM marts.verdict_changes AS v
LEFT JOIN main.raw_challenges AS c
    ON c.slug = v.slug AND c.verdict = v.verdict AND c.date >= v.as_of
QUALIFY row_number() OVER (
    PARTITION BY v.slug ORDER BY v.as_of DESC, c.date DESC NULLS LAST
) = 1
