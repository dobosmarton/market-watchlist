MODEL (
    name marts.profile,
    kind VIEW
);

-- What kind of company each one is and whether it burns cash: one row per company, its
-- strategy, bet, screen and bank from marts.strategies, burns_cash and runway_years from
-- marts.funding.
SELECT s.*, f.burns_cash, f.runway_years
FROM marts.strategies AS s
LEFT JOIN marts.funding AS f USING (slug)
