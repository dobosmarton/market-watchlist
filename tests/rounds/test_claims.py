"""The claims taken from a made-up page (ACME), their sample and the check of its close."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from wl.rounds.claim_files import (
    STORE_SKIP,
    PageClaims,
    Standing,
    changed_ids,
    claim_record,
    drop_verdicts,
    page_record,
    standing_of,
)
from wl.rounds.claims import (
    SAMPLE_SIZE,
    Claim,
    Update,
    claims_of,
    newest_update,
    sampled,
    store_figures,
)
from wl.rounds.figures import figures_in
from wl.rounds.page_format import NEWS, PRICE, REPORTED
from wl.rounds.snapshot_check import base_close_day, price_check, with_snapshot_check
from wl.rounds.source_classes import SourceRules, classify, rules_from

ROUND = date(2030, 3, 15)
PREVIOUS = date(2030, 3, 8)
RELEASE = "https://ir.acme.example/q4-release"
REPORT = "https://ir.acme.example/q4-2029"
PRESS = "https://news.example.com/acme-target"
RULES = SourceRules((
    ("acme.example", "primary"),
    ("news.example.com", "secondary"),
    ("news.example.com/summaries", "weak"),
    ("data.example.com/stocks/*/transcripts", "weak"),
))  # fmt: skip
PAGE = f"""\
# ACME Corp (ACME)

**Research status:** Q4 reviewed · **As of:** 2030-03-15 · **Theme:** Industrials

## Research update: 2030-03-15

**Latest period reviewed:** Q4 2029 · **Primary source:** [ACME Q4 2029 report (2030-03-01)]({REPORT})

**Reported evidence**

- Q4 revenue $120.5m, up 4.2% year on year ([ACME Q4 release]({RELEASE})).
- Order intake of 1,200 units in Q4, against 1,150 a year earlier.
- The board kept its dividend policy.

**News since last update**

- 2030-03-12: Example Bank raised its target to $30 from $25 ([Example News]({PRESS})).
- 2030-03-13: ACME named a new CFO, starting 1 May 2030.
- Three contracts were signed ([Example News]({PRESS})):
  - a rail order worth €40m;
  - a port order worth €12m ([ACME release]({RELEASE})).

**Price and market snapshot**

- NYSE close **$21.00** (USD) on 2030-03-14, up 5.0% from $20.00 on 2030-03-07 (watchlist-data (Twelve Data daily close, XNYS)).
- 52-week range $15.00–25.00 (watchlist-data).
- The sector index rose 1.2% over the same days (Twelve Data).

**Interpretation (inference)**

Unchanged versus 2030-03-08: revenue grew 4.2%.

**What to check next**

Q1 results on 2030-05-12: revenue above $125m.

## Research update: 2030-03-08

**Reported evidence**

- Old figure 3.0%.
"""  # noqa: E501, RUF001 (a page's lines are long and its ranges take an en dash)
CLOSES = {date(2030, 3, 6): 19.50, date(2030, 3, 7): 20.00, date(2030, 3, 14): 21.00}


def update_of(text: str) -> Update:
    update = newest_update(text)
    if update is None:
        pytest.fail("the page has no research update")
    return update


def claims() -> list[Claim]:
    return claims_of("acme", update_of(PAGE), RULES)


def claim_with(words: str) -> Claim:
    return next(claim for claim in claims() if words in claim.text)


def test_the_newest_update_knows_the_previous_one() -> None:
    assert update_of(PAGE).previous == PREVIOUS


def test_a_linked_claim_keeps_its_own_links() -> None:
    assert claim_with("Q4 revenue").urls == (RELEASE,)


def test_an_unlinked_reported_claim_falls_back_to_the_primary_source() -> None:
    assert claim_with("Order intake").urls == (REPORT,)


def test_an_unlinked_news_claim_is_unsourced() -> None:
    assert claim_with("new CFO").source_class == "unsourced"


def test_an_unlinked_price_claim_that_cites_the_store_rests_on_the_store() -> None:
    assert claim_with("52-week range").source_class == "store"


def test_an_unlinked_price_claim_that_cites_no_store_is_unsourced() -> None:
    assert claim_with("sector index").source_class == "unsourced"


def test_a_nested_bullet_without_links_takes_its_parents() -> None:
    assert claim_with("rail order").urls == (PRESS,)


def test_a_nested_bullet_with_links_keeps_its_own() -> None:
    assert claim_with("port order").urls == (RELEASE,)


def test_a_bullet_without_a_figure_is_no_claim() -> None:
    assert not any("dividend policy" in claim.text for claim in claims())


def test_the_interpretation_and_the_next_checks_give_no_claims() -> None:
    assert {claim.part for claim in claims()} == {REPORTED, NEWS, PRICE}


def test_claims_are_numbered_in_page_order() -> None:
    assert [claim.id for claim in claims()][:3] == ["acme-1", "acme-2", "acme-3"]


@pytest.mark.parametrize(
    ("text", "figures"),
    [
        pytest.param("Revenue $120.5m, up 4.2%.", ("$120.5m", "4.2%"), id="amount and percent"),
        pytest.param("Closed at DKK 1,405.00.", ("DKK 1,405.00",), id="currency code"),
        pytest.param("Range €15.00–25.00.", ("€15.00–25.00",), id="range"),  # noqa: RUF001
        pytest.param("Filed on 2030-03-12.", ("2030-03-12",), id="iso date"),
        pytest.param("Paid on 28 Dec and 1 May 2030.", ("28 Dec", "1 May 2030"), id="day month"),
        pytest.param("Topline in Q3 2030.", ("Q3 2030",), id="period"),
        pytest.param(
            "Due in the first half of 2030.", ("first half of 2030",), id="period in words"
        ),
        pytest.param("On 42.5m shares.", ("42.5m",), id="scaled count"),
        pytest.param("659 patients enrolled.", ("659 patients",), id="count with unit"),
        pytest.param("It fell −6.7%.", ("−6.7%",), id="minus sign"),  # noqa: RUF001
        pytest.param("Form 4 and 8-K filed, Phase 3 continues.", (), id="identifiers"),
        pytest.param("[Release (2030-03-01)](https://acme.example/r) only.", (), id="link"),
    ],
)
def test_figures_are_found_as_written(text: str, figures: tuple[str, ...]) -> None:
    assert figures_in(text) == figures


@pytest.mark.parametrize(
    ("url", "source_class"),
    [
        pytest.param("https://www.acme.example/ir", "primary", id="host"),
        pytest.param("https://ir.acme.example/q4", "primary", id="subdomain"),
        pytest.param("https://news.example.com/acme", "secondary", id="press"),
        pytest.param("https://news.example.com/summaries/acme", "weak", id="longer path wins"),
        pytest.param("https://data.example.com/stocks/acme/transcripts/1", "weak", id="wildcard"),
        pytest.param("https://forum.example.org/acme", "weak", id="unknown host"),
    ],
)
def test_a_link_is_classed_by_the_longest_matching_entry(url: str, source_class: str) -> None:
    assert classify(url, RULES) == source_class


def test_a_claim_takes_the_weakest_class_of_its_links() -> None:
    update = update_of(PAGE.replace(RELEASE, "https://forum.example.org/acme"))
    revenue = next(c for c in claims_of("acme", update, RULES) if "Q4 revenue" in c.text)
    assert revenue.source_class == "weak"


def test_source_rules_are_read_per_class() -> None:
    rules = rules_from("primary: [SEC.gov]\nweak: [forum.example.org]\n")
    assert rules.entries == (("sec.gov", "primary"), ("forum.example.org", "weak"))


# ---------------------------------------------------------------- figures the store gives
STORE_SENTENCE = "Shares fell 3.5% on 12 Mar (watchlist-data)."
LINKED = f"Peers fell 2.0% ([Example News]({PRESS}))."


def test_every_figure_of_a_claim_resting_on_the_store_is_skipped() -> None:
    assert claim_with("52-week range").skipped == ("$15.00–25.00",)  # noqa: RUF001


def test_the_figures_of_a_sentence_citing_the_store_without_a_link_are_skipped() -> None:
    assert store_figures(f"{STORE_SENTENCE} {LINKED}") == ("3.5%", "12 Mar")


def test_a_figure_also_written_in_a_linked_sentence_is_left_to_the_verifier() -> None:
    linked = LINKED.replace("2.0%", "3.5% on 12 Mar")
    assert store_figures(f"{STORE_SENTENCE} {linked}") == ()


def test_a_sentence_citing_the_store_with_a_link_is_left_to_the_verifier() -> None:
    assert store_figures(f"Shares fell 3.5% (watchlist-data; [News]({PRESS}))") == ()


def test_a_sentence_naming_the_store_beside_another_source_is_left_to_the_verifier() -> None:
    text = "No 5%-holder filing after 11 Dec in the watchlist-data brief or on EDGAR."
    assert store_figures(text) == ()


def test_a_figure_after_the_stores_citation_in_its_sentence_is_left_to_the_verifier() -> None:
    text = "Shares fell 3.5% on 12 Mar (watchlist-data), while peers fell 2.0%."
    assert store_figures(text) == ("3.5%", "12 Mar")


def test_a_clause_after_a_semicolon_keeps_its_own_source() -> None:
    text = "Shares fell 3.5% on 12 Mar (watchlist-data); peers fell 2.0% (Example News)."
    assert store_figures(text) == ("3.5%", "12 Mar")


def test_a_claim_whose_every_figure_is_skipped_is_never_sampled() -> None:
    store_only = Claim(
        id="acme-13", part=NEWS, text=STORE_SENTENCE, figures=("3.5%", "12 Mar"), urls=(),
        source_class="unsourced", skipped=("3.5%", "12 Mar"),
    )  # fmt: skip
    assert "acme-13" not in sampled_ids([*many_claims(), store_only], sample_all=True)


def test_the_claims_file_gives_each_skipped_figure_its_verdict_and_reason() -> None:
    assert claim_record(claim_with("52-week range"))["checked"] == [
        {"figure": "$15.00–25.00", "verdict": "skipped", "found": STORE_SKIP, "url": ""}  # noqa: RUF001
    ]


# ---------------------------------------------------------------- the store check
SNAPSHOT = (
    "NYSE close **$21.00** (USD) on 2030-03-14, up 5.0% from $20.00 on 2030-03-07 "
    "(watchlist-data (Twelve Data daily close, XNYS))."
)


@pytest.mark.parametrize(
    ("text", "closes", "verdict"),
    [
        pytest.param(SNAPSHOT, CLOSES, "confirmed", id="agrees"),
        pytest.param(SNAPSHOT.replace("up 5.0%", "−5.0%"), CLOSES, "differs", id="sign"),  # noqa: RUF001
        pytest.param(SNAPSHOT, {**CLOSES, date(2030, 3, 14): 21.40}, "differs", id="close"),
        pytest.param(SNAPSHOT.replace("5.0%", "6.0%"), CLOSES, "differs", id="change"),
        pytest.param(SNAPSHOT.replace("$20.00", "$19.50"), CLOSES, "differs", id="base close"),
        pytest.param(SNAPSHOT.replace("2030-03-14", "2030-03-13"), CLOSES, "differs", id="date"),
    ],
)
def test_the_snapshot_close_is_checked_against_the_store(
    text: str, closes: dict[date, float], verdict: str
) -> None:
    assert price_check(text, closes, PREVIOUS).verdict == verdict


def test_a_differing_close_names_the_stores_figure() -> None:
    found = price_check(SNAPSHOT, {**CLOSES, date(2030, 3, 14): 21.40}, PREVIOUS).found
    assert found == "store close 21.40 on 2030-03-14, +7.0% from 20.00 on 2030-03-07"


def test_a_rounded_close_agrees_with_the_store() -> None:
    text = SNAPSHOT.replace("$21.00", "$21").replace("5.0%", "5%")
    assert price_check(text, {**CLOSES, date(2030, 3, 14): 20.96}, PREVIOUS).verdict == (
        "confirmed"
    )


def test_only_the_store_claim_gets_a_store_verdict() -> None:
    checked = with_snapshot_check(claims(), CLOSES, PREVIOUS)
    assert [claim.id for claim in checked if claim.store] == [claim_with("NYSE close").id]


def test_the_base_close_is_the_last_close_before_the_previous_review() -> None:
    assert base_close_day(CLOSES, PREVIOUS) == date(2030, 3, 7)


def test_without_a_close_before_the_previous_review_there_is_no_base_close() -> None:
    assert base_close_day(CLOSES, date(2030, 3, 6)) is None


def test_the_omission_window_starts_on_the_base_close_day() -> None:
    page = PageClaims("acme", update_of(PAGE), Standing(), (), base_day=date(2030, 3, 7))
    assert page_record(page, RULES)["window_start"] == "2030-03-07"


def test_without_the_store_the_omission_window_starts_on_the_previous_review() -> None:
    page = PageClaims("acme", update_of(PAGE), Standing(), (), base_day=None)
    assert page_record(page, RULES)["window_start"] == "2030-03-08"


# ---------------------------------------------------------------- the sample
REPORTED_CLAIMS = 4


def many_claims() -> list[Claim]:
    """Return twelve linked claims: four of Reported evidence, eight of News."""
    return [
        Claim(
            id=f"acme-{n}", part=REPORTED if n <= REPORTED_CLAIMS else NEWS,
            text=f"Figure {n}%.",
            figures=(f"{n}%",), urls=(RELEASE,), source_class="primary",
        )
        for n in range(1, 13)
    ]  # fmt: skip


def sampled_ids(items: list[Claim], *, sample_all: bool = False) -> list[str]:
    chosen = sampled(items, "acme", ROUND, sample_all=sample_all)
    return [claim.id for claim in chosen if claim.sample]


def test_the_seeded_sample_is_the_same_on_every_run() -> None:
    assert sampled_ids(many_claims()) == sampled_ids(many_claims())


def test_the_sample_takes_five_claims() -> None:
    assert len(sampled_ids(many_claims())) == SAMPLE_SIZE


def test_the_sample_takes_reported_evidence_first() -> None:
    assert {"acme-1", "acme-2", "acme-3", "acme-4"} <= set(sampled_ids(many_claims()))


def test_unsourced_news_is_sampled_beside_the_five() -> None:
    unsourced = Claim(
        id="acme-13", part=NEWS, text="CFO left on 1 May.", figures=("1 May",), urls=(),
        source_class="unsourced",
    )  # fmt: skip
    assert len(sampled_ids([*many_claims(), unsourced])) == SAMPLE_SIZE + 1


def test_a_held_or_moved_page_samples_every_claim() -> None:
    assert len(sampled_ids(many_claims(), sample_all=True)) == len(many_claims())


def test_a_claim_that_rests_on_the_store_is_never_sampled() -> None:
    assert claim_with("52-week range").id not in sampled_ids(claims(), sample_all=True)


def test_a_claim_with_a_store_verdict_is_never_sampled() -> None:
    checked = with_snapshot_check(claims(), CLOSES, PREVIOUS)
    assert claim_with("NYSE close").id not in sampled_ids(checked, sample_all=True)


# ---------------------------------------------------------------- the research file
NOTE = {
    "reviews": [
        {"date": PREVIOUS, "change": "unchanged"},
        {"date": ROUND, "change": "weakened", "source_url": RELEASE},
    ],
    "checks": [
        {"id": "q4-orders", "status": "failed", "judged": ROUND},
        {"id": "q3-margin", "status": "passed", "judged": PREVIOUS},
        {"id": "cash", "question": "Cash above $50m"},
    ],
}


@pytest.mark.parametrize(
    ("change", "moved"),
    [
        pytest.param("weakened", True, id="weakened"),
        pytest.param("strengthened", True, id="strengthened"),
        pytest.param("mixed", True, id="mixed"),
        pytest.param("unchanged", False, id="unchanged"),
    ],
)
def test_the_rounds_review_moves_the_view_unless_unchanged(change: str, moved: bool) -> None:  # noqa: FBT001
    note = {"reviews": [{"date": ROUND, "change": change}]}
    assert standing_of(note, ROUND).view_moved is moved


def test_the_checks_judged_in_the_round_are_listed() -> None:
    assert standing_of(NOTE, ROUND).judged == ("q4-orders",)


def test_the_rounds_review_gives_its_source() -> None:
    assert standing_of(NOTE, ROUND).review_source_url == RELEASE


def test_a_missing_research_file_changes_nothing() -> None:
    assert standing_of({}, ROUND) == Standing()


# ---------------------------------------------------------------- a rerun
def test_a_rerun_names_the_claims_whose_text_changed(tmp_path: Path) -> None:
    path = tmp_path / "acme.json"
    first = claims()
    path.write_text(json.dumps({"claims": [claim_record(claim) for claim in first]}))
    corrected = [first[0], replace(first[1], text="Order intake of 1,190 units.")]
    assert changed_ids(path, corrected) == [first[1].id]


def test_a_first_run_names_no_changed_claims(tmp_path: Path) -> None:
    assert changed_ids(tmp_path / "acme.json", claims()) == []


def test_a_rerun_drops_the_verdicts_of_changed_claims(tmp_path: Path) -> None:
    path = tmp_path / "acme.json"
    entries: list[dict[str, object]] = [{"id": f"acme-{n}", "figures": []} for n in (1, 2)]
    path.write_text(json.dumps({"slug": "acme", "verdicts": entries, "omissions": []}))
    drop_verdicts(path, ["acme-2"])
    assert json.loads(path.read_text())["verdicts"] == entries[:1]
