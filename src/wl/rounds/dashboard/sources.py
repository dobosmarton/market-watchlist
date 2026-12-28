"""What the dashboard's data files are built from, read once."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from wl.mcp_server import track_record_of
from wl.rounds.values import text

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import date

    from wl.rounds.values import Fields
    from wl.rounds.workspace import Workspace
    from wl.store import Store

# each review with its grounds in words, worded as marts.research words the view's: the checks
# it cites with how each turned out, failed first ('2 checks judged (q3-orders failed,
# cash-conversion partly)'), the event ('an event: Order guide cut'), or both joined with '; and '
REVIEWS = """
    WITH cited AS (
        SELECT g.slug, g.date, count(*) AS checks,
               string_agg(k.id || ' ' || k.status, ', ' ORDER BY k.status, k.id) AS results
        FROM raw_review_grounds AS g
        JOIN raw_checks AS k ON k.slug = g.slug AND k.id = g.check_id
        GROUP BY g.slug, g.date
    )
    SELECT r.slug, r.date, r.change, r.period, r.note,
           nullif(concat_ws('; and ',
               printf('%d %s judged (%s)', c.checks,
                      CASE WHEN c.checks = 1 THEN 'check' ELSE 'checks' END, c.results),
               'an event: ' || r.grounds_event), '') AS grounds
    FROM raw_reviews AS r LEFT JOIN cited AS c USING (slug, date)
"""


@dataclass(frozen=True, slots=True)
class Sources:
    store: Store
    workspace: Workspace
    today: date
    names: Mapping[str, str]  # the watchlist's short names, so every chart uses the same ones
    research: Mapping[str, Fields]  # marts.research, by company
    reviews: Mapping[tuple[str, str], Fields]  # by company and date
    record: Fields  # what the `track_record` tool returns, so the two cannot drift

    def review(self, slug: str, when: str) -> Fields:
        """Return a review the page is about, or say that the store does not have it."""
        found = self.reviews.get((slug, when))
        if found is None:
            msg = f"{slug}: no review of {when} in the store: run `wl refresh research`"
            raise ValueError(msg)
        return found

    @classmethod
    def read(cls, store: Store, workspace: Workspace, today: date) -> Self:
        names = store.query("SELECT slug, name FROM companies")
        return cls(
            store=store,
            workspace=workspace,
            today=today,
            names={text(r, "slug"): text(r, "name") for r in names},
            research={text(r, "slug"): r for r in store.query("SELECT * FROM research")},
            reviews={(text(r, "slug"), str(r["date"])): r for r in store.query(REVIEWS)},
            record=track_record_of(store),
        )
