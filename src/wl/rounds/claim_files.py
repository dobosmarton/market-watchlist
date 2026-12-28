"""Write the claims files of a round, one JSON per page, for the verifier agents.

Every page whose newest update is the round's gets ``claims/<slug>.json``. The page's snapshot
close is checked against the store here, so that claim has its verdict and is not sampled. The
omission sweep's window starts on the day of the close before the previous review, since a
release after that close was never seen by the last round. On a rerun, a claim whose text changed
loses its verdict, so the gate asks for a new one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING

from wl.rounds.claims import UNSOURCED, claims_of, newest_update, sampled
from wl.rounds.closes import closes_before
from wl.rounds.pages import MOVES_THE_VIEW
from wl.rounds.snapshot_check import base_close_day, with_snapshot_check
from wl.rounds.source_classes import classify, load_rules
from wl.rounds.values import items, mapping, mappings, text, text_or_none, yaml_fields
from wl.rounds.verdicts import SKIPPED

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import date
    from pathlib import Path

    from wl.rounds.claims import Claim, Update
    from wl.rounds.closes import Close
    from wl.rounds.source_classes import SourceRules
    from wl.rounds.values import Fields
    from wl.rounds.workspace import Round, Workspace
    from wl.store import Store

STORE_SKIP = "the page gives watchlist-data, which has no public URL"


@dataclass(frozen=True, slots=True)
class Standing:
    """What the round did to the company, which decides how much of its page is sampled."""

    held: bool = False
    view_moved: bool = False
    judged: tuple[str, ...] = ()  # the checks the round's review judged
    review_source_url: str | None = None

    @property
    def sample_all(self) -> bool:
        return self.held or self.view_moved or bool(self.judged)

    @property
    def sweep(self) -> bool:
        return self.held or self.view_moved


@dataclass(frozen=True, slots=True)
class PageClaims:
    """One page's update with its claims and what the round did to the company."""

    slug: str
    update: Update
    standing: Standing
    claims: tuple[Claim, ...]
    base_day: date | None  # the day of the close before the previous review


def extract_claims(store: Store, workspace: Workspace, round_: Round) -> list[str]:
    """Write the claims of every page the round updated; return the lines to print."""
    rules = load_rules(workspace.source_classes)
    pages = {
        path.stem: newest_update(path.read_text(encoding="utf-8"))
        for path in sorted(workspace.companies.glob("*.md"))
    }
    due = {slug: update for slug, update in pages.items() if update and update.day == round_.day}
    held = {text(row, "slug") for row in store.query("SELECT slug FROM positions")}
    closes = closes_before(store, round_.day + timedelta(days=1))  # a page may use that day's
    round_.claims.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    found: list[PageClaims] = []
    for slug, update in due.items():
        note = _research_note(workspace.settings.research_dir / f"{slug}.yaml")
        standing = replace(standing_of(note, round_.day), held=slug in held)
        page = page_claims(slug, update, standing, rules, closes.get(slug, ()))
        lines += [page_line(page), *_write(round_, page, rules)]
        found.append(page)
    return [*lines, total_line(len(pages) - len(due), found)]


def page_claims(
    slug: str, update: Update, standing: Standing, rules: SourceRules, closes: Sequence[Close]
) -> PageClaims:
    by_day = {close.date: close.close for close in closes}
    checked = with_snapshot_check(claims_of(slug, update, rules), by_day, update.previous)
    claims = sampled(checked, slug, update.day, sample_all=standing.sample_all)
    return PageClaims(
        slug, update, standing, tuple(claims), base_close_day(by_day, update.previous)
    )


# ---------------------------------------------------------------- the notes file
def standing_of(note: Fields, round_date: date) -> Standing:
    """Read the round's review and the checks it judged from a research notes file."""
    when = round_date.isoformat()
    reviews = [r for r in mappings(note.get("reviews")) if str(r.get("date")) == when]
    review: Fields = reviews[0] if reviews else {}
    judged = tuple(
        str(check.get("id"))
        for check in mappings(note.get("checks"))
        if str(check.get("judged")) == when
    )
    return Standing(
        view_moved=review.get("change") in MOVES_THE_VIEW,
        judged=judged,
        review_source_url=text_or_none(review.get("source_url")),
    )


def _research_note(path: Path) -> Fields:
    return yaml_fields(path) if path.exists() else {}


# ---------------------------------------------------------------- the files
def _write(round_: Round, page: PageClaims, rules: SourceRules) -> list[str]:
    """Write the claims file; on a rerun, name the changed claims and drop their verdicts."""
    path = round_.claims / f"{page.slug}.json"
    changed = changed_ids(path, page.claims)
    _write_json(path, page_record(page, rules))
    dropped = drop_verdicts(round_.verdicts / f"{page.slug}.json", changed)
    return [
        *([f"    changed since the last run: {', '.join(changed)}"] if changed else []),
        *([f"    old verdicts dropped, verify again: {', '.join(dropped)}"] if dropped else []),
    ]


def _write_json(path: Path, fields: Mapping[str, object]) -> None:
    path.write_text(json.dumps(fields, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def page_record(page: PageClaims, rules: SourceRules) -> dict[str, object]:
    """Return the claims file, which the verifiers' brief documents."""
    update, standing = page.update, page.standing
    review_url = standing.review_source_url
    window_start = page.base_day or update.previous
    return {
        "slug": page.slug,
        "company": update.company,
        "round": update.day.isoformat(),
        "previous_review": update.previous.isoformat() if update.previous else None,
        "window_start": window_start.isoformat() if window_start else None,
        "held": standing.held,
        "view_moved": standing.view_moved,
        "omission_sweep": standing.sweep,
        "judged_checks": list(standing.judged),
        "review_source_url": review_url,
        "review_source_class": classify(review_url, rules) if review_url else None,
        "primary_source": list(update.primary),
        "claims": [claim_record(claim) for claim in page.claims],
    }


def claim_record(claim: Claim) -> dict[str, object]:
    record: dict[str, object] = {
        "id": claim.id,
        "part": claim.part,
        "text": claim.text,
        "figures": list(claim.figures),
        "urls": list(claim.urls),
        "source_class": claim.source_class,
        "sample": claim.sample,
        "checked": [
            {"figure": figure, "verdict": SKIPPED, "found": STORE_SKIP, "url": ""}
            for figure in claim.skipped
        ],
    }
    if claim.store:
        record |= {"verdict": claim.store.verdict, "found": claim.store.found}
    return record


def changed_ids(path: Path, claims: Sequence[Claim]) -> list[str]:
    """List the ids whose text differs from an earlier run's file (none without one)."""
    if not path.exists():
        return []
    earlier = {
        str(claim.get("id")): claim.get("text")
        for claim in mappings(mapping(json.loads(path.read_bytes())).get("claims"))
    }
    return [claim.id for claim in claims if earlier.get(claim.id) != claim.text]


def drop_verdicts(path: Path, ids: Sequence[str]) -> list[str]:
    """Remove the verdicts of the given claims, so the gate asks for new ones; list them."""
    if not ids or not path.exists():
        return []
    try:
        fields = dict(mapping(json.loads(path.read_bytes())))
    except json.JSONDecodeError:
        return []  # the verdicts step reports a file that does not parse
    entries = items(fields.get("verdicts"))
    dropped = [entry for entry in entries if mapping(entry).get("id") in ids]
    if dropped:
        fields["verdicts"] = [entry for entry in entries if entry not in dropped]
        _write_json(path, fields)
    return [str(mapping(entry).get("id")) for entry in dropped]


# ---------------------------------------------------------------- what is printed
def page_line(page: PageClaims) -> str:
    claims = page.claims
    sample = sum(claim.sample for claim in claims)
    unsourced = sum(claim.source_class == UNSOURCED for claim in claims)
    checked = next((claim for claim in claims if claim.store), None)
    store = f"{checked.store.verdict} ({checked.store.found})" if checked and checked.store else "-"
    why = [name for name, on in _reasons(page.standing) if on]
    return (
        f"{page.slug:9} claims {len(claims):3} sampled {sample:3} unsourced {unsourced:2} "
        f"store {store}{' [' + ', '.join(why) + ']' if why else ''}"
    )


def _reasons(standing: Standing) -> list[tuple[str, bool]]:
    return [
        ("held", standing.held),
        ("view moved", standing.view_moved),
        ("checks judged", bool(standing.judged)),
    ]


def total_line(older: int, pages: Sequence[PageClaims]) -> str:
    claims = [claim for page in pages for claim in page.claims]
    verdicts = [claim.store.verdict for claim in claims if claim.store]
    return (
        f"pages {len(pages)} (skipped {older} with an older update), claims {len(claims)}, "
        f"sampled {sum(claim.sample for claim in claims)}, "
        f"unsourced {sum(claim.source_class == UNSOURCED for claim in claims)}; "
        f"store check: {verdicts.count('confirmed')} confirmed, {verdicts.count('differs')} differ"
    )
