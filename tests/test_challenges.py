from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
import yaml

from wl.mcp_server import SignalFilter, score_of, signals_of
from wl.models import Challenge, ChallengeOutcome, ResearchNote, ScoreStep
from wl.sources.base import ProviderError
from wl.sources.research import parse_note
from wl.store import Store

from .conftest import with_industry, with_notes
from .test_scores import figures, with_peers

if TYPE_CHECKING:
    from wl.models import StepCause
    from wl.settings import Settings
    from wl.store import Row

EXAMPLE = Path(__file__).parents[1] / "research.example" / "acme.yaml"
BEFORE = date(2026, 12, 15)
CROSSED = date(2026, 12, 16)  # the day ACME's verdict moved from hold to buy
TODAY = date(2026, 12, 18)
PEERS_MOVE = 25 * 0.15 * 1.0 / 0.55  # the peers part from 0 to +1 at weight 0.15 of 0.55: +6.8
CHALLENGE_DUE = (
    "Verdict moved from hold to buy on 16 Dec 2026 (peers +6.8 points); no bear-case review since"
)


# ---------------------------------------------------------------- helpers
def log_day(store: Store, as_of: date, score: float, verdict: str | None, **parts: float) -> None:
    """Log ACME's score on a day as a refresh would, each part at its weight in WEIGHTS."""
    store.query(
        "INSERT INTO score_log (as_of, slug, score, verdict, gate, coverage_pct, held, buy_from, "
        "sell_to, logged_at, ruleset) "
        "VALUES (?, 'acme', ?, ?, NULL, 55, FALSE, 65, 35, ?, 'established')",
        [as_of, score, verdict, logged_at(as_of)],
    )
    for part, value in parts.items():
        store.query(
            "INSERT INTO score_part_log VALUES (?, 'acme', ?, ?, ?, NULL, 4, now())",
            [as_of, part, value, WEIGHTS[part]],
        )


def logged_at(as_of: date) -> datetime:
    """When a refresh logs a day's scores: at noon (UTC) on the day after its closes."""
    noon = datetime(as_of.year, as_of.month, as_of.day, 12, tzinfo=UTC) + timedelta(days=1)
    return noon.replace(tzinfo=None)  # as the store keeps times


def step(cause: StepCause, before: float, after: float, **fields: object) -> ScoreStep:
    """One step of the refresh that logged CROSSED, holding below 65 and buying from there."""
    return ScoreStep.model_validate({
        "run_at": logged_at(CROSSED) - timedelta(hours=1), "seq": 0, "slug": "acme",
        "step": cause, "cause": cause, "score_before": before, "score_after": after,
        "verdict_before": "buy" if before >= 65 else "hold",
        "verdict_after": "buy" if after >= 65 else "hold",
        "gate_before": None, "gate_after": None, "buy_from_before": 65.0, "buy_from_after": 65.0,
        **fields,
    })  # fmt: skip


def with_steps(store: Store, *steps: ScoreStep, at: datetime | None = None) -> None:
    """Log these steps in order, as the refresh that logged CROSSED did, or at another time."""
    for seq, one_step in enumerate(steps):
        run_at = one_step.run_at if at is None else at
        store.log_steps([one_step.model_copy(update={"seq": seq, "run_at": run_at})])
        store.query(
            "UPDATE score_steps SET logged_at = ? WHERE run_at = ? AND seq = ?",
            [run_at, run_at, seq],
        )


WEIGHTS = {"thesis": 0.3, "peers": 0.15, "strength": 0.1, "history": 0.15}


def crossed_to_buy(store: Store) -> None:
    """ACME at hold on 15 Dec, at buy on 16 Dec after its peers part went from 0 to +1."""
    log_day(store, BEFORE, 62.0, "hold", thesis=1.0, peers=0.0, strength=0.5)
    log_day(store, CROSSED, 69.0, "buy", thesis=1.0, peers=1.0, strength=0.5)


def changes(store: Store) -> list[Row]:
    return store.query("SELECT * FROM verdict_changes ORDER BY as_of")


def challenged(on: date, outcome: ChallengeOutcome = "stands") -> Challenge:
    return Challenge(slug="acme", date=on, verdict="buy", outcome=outcome, note="The case.")


def with_challenges(store: Store, *challenges: Challenge) -> None:
    """Load ACME's example notes with these challenges instead of the example's."""
    note = parse_note("acme", EXAMPLE).model_copy(update={"challenges": challenges})
    store.replace_research("acme", [note])


def score_signals(store: Store) -> list[tuple[object, ...]]:
    rows = store.query(
        "SELECT kind, date, standing FROM signals WHERE category = 'score' ORDER BY kind"
    )
    return [tuple(row.values()) for row in rows]


def write_note(tmp_path: Path, **fields: object) -> Path:
    path = tmp_path / "acme.yaml"
    path.write_text(yaml.safe_dump({"thesis": "t", **fields}), encoding="utf-8")
    return path


def a_challenge(day: str, **fields: object) -> dict[str, object]:
    return {"date": day, "verdict": "buy", "outcome": "fragile", "note": "n", **fields}


def fragility(store: Store) -> dict[str, bool]:
    """Log today's scores as a refresh does, and say which of ACME's parts its verdict rests on."""
    store.log_scores()
    rows = store.query("SELECT part, crosses FROM score_fragility WHERE slug = 'acme'")
    return {str(row["part"]): bool(row["crosses"]) for row in rows}


# ---------------------------------------------------------------- verdict changes
def test_a_crossing_names_the_part_that_moved_the_score_most(loaded: Store) -> None:
    crossed_to_buy(loaded)

    (row,) = changes(loaded)

    assert (row["before_as_of"], row["before_verdict"], row["verdict"], row["moved_part"]) == (
        BEFORE, "hold", "buy", "peers",
    )  # fmt: skip
    assert row["moved_points"] == pytest.approx(PEERS_MOVE)


def test_a_part_absent_the_day_before_counts_from_zero(loaded: Store) -> None:
    log_day(loaded, BEFORE, 70.0, "buy", thesis=1.0, strength=0.5)
    # the history part comes in at -2, a part of weight 0.15 among 0.55
    log_day(loaded, CROSSED, 60.0, "hold", thesis=1.0, strength=0.5, history=-2.0)

    (row,) = changes(loaded)

    assert (row["moved_part"], row["moved_points"]) == (
        "history", pytest.approx(-25 * 0.15 * 2 / 0.55),
    )  # fmt: skip


def test_a_verdict_that_held_is_no_crossing(loaded: Store) -> None:
    log_day(loaded, BEFORE, 66.0, "buy", thesis=1.0, peers=0.0)
    log_day(loaded, CROSSED, 72.0, "buy", thesis=1.0, peers=1.0)

    assert changes(loaded) == []


def test_a_companys_first_logged_day_is_no_crossing(loaded: Store) -> None:
    log_day(loaded, CROSSED, 69.0, "buy", thesis=1.0, peers=1.0)

    assert changes(loaded) == []


def test_a_day_without_a_verdict_is_no_crossing(loaded: Store) -> None:
    log_day(loaded, BEFORE, 62.0, None, thesis=1.0)
    log_day(loaded, CROSSED, 69.0, "buy", thesis=1.0, peers=1.0)

    assert changes(loaded) == []


# ---------------------------------------------------------------- why a verdict changed
def cause(store: Store) -> tuple[object, ...]:
    (row,) = changes(store)
    return (row["cause"], row["largest_cause"], row["review_wanted"])


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        pytest.param([], (None, None, True), id="older than the step log"),
        pytest.param([step("company", 62, 69)], ("company", "company", True), id="the company"),
        pytest.param([step("price", 62, 69)], ("price", "price", True), id="its price"),
        pytest.param([step("untraced", 62, 69)], ("untraced", "untraced", True), id="untraced"),
        pytest.param([step("figures", 62, 69)], ("figures", "figures", False), id="past figures"),
        pytest.param([step("peers", 62, 69)], ("peers", "peers", False), id="its peers"),
        pytest.param([step("industry", 62, 69)], ("industry", "industry", False), id="industry"),
        pytest.param([step("trade", 62, 69)], ("trade", "trade", False), id="a trade"),
        pytest.param([step("rules", 62, 69)], ("rules", "rules", False), id="the rules"),
        pytest.param(
            [step("company", 62, 64.5), step("rules", 64.5, 69)], ("rules", "rules", False),
            id="the company moved it less",
        ),
        pytest.param(
            [step("company", 62, 64.9), step("peers", 64.9, 65.2), step("rules", 65.2, 69)],
            ("peers", "rules", False), id="brought by one, most points from another",
        ),
        pytest.param(
            [step("company", 62, 64.9), step("peers", 64.9, 66), step("rules", 66, 67.5)],
            ("peers", "company", True), id="most points from the company",
        ),
        pytest.param(
            [step("company", 62, 66), step("price", 66, 63), step("peers", 63, 69)],
            ("peers", "peers", False), id="the last to bring it in counts",
        ),
    ],
)  # fmt: skip
def test_a_crossings_cause(
    loaded: Store, steps: list[ScoreStep], expected: tuple[object, ...]
) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, *steps)

    assert cause(loaded) == expected


def test_a_buy_line_that_came_down_is_the_cause_though_the_score_fell(loaded: Store) -> None:
    log_day(loaded, BEFORE, 70.0, "hold", thesis=1.0)
    log_day(loaded, CROSSED, 68.6, "buy", thesis=1.0)
    loaded.query("UPDATE score_log SET buy_from = 75 WHERE as_of = ?", [BEFORE])
    with_steps(
        loaded,
        step("price", 70, 70.1, verdict_before="hold", verdict_after="hold",
             buy_from_before=75, buy_from_after=75),
        step("figures", 70.1, 68.6, verdict_before="hold", buy_from_before=75),
    )  # fmt: skip

    (row,) = changes(loaded)

    assert (row["cause"], row["largest_cause"], row["review_wanted"], row["causes"]) == (
        "figures", None, False, "figures -1.5, price +0.1; buy line 75 to 65",
    )  # fmt: skip


def test_a_sell_line_that_moved_is_named_though_no_point_did(loaded: Store) -> None:
    log_day(loaded, BEFORE, 40.0, "hold", thesis=-1.0)
    log_day(loaded, CROSSED, 40.0, "sell", thesis=-1.0)
    loaded.query("UPDATE score_log SET sell_to = 42 WHERE as_of = ?", [CROSSED])
    with_steps(loaded, step("rules", 40, 40, verdict_after="sell"))

    assert changes(loaded)[0]["causes"] == "no points; sell line 35 to 42"


@pytest.mark.parametrize(
    ("before_gate", "gate", "ending"),
    [
        pytest.param(None, "an open thesis", "; held back: an open thesis", id="a gate came"),
        pytest.param("an open thesis", None, "; no longer held back: an open thesis", id="it went"),
        pytest.param("an open thesis", "an open thesis", "", id="it stayed"),
    ],
)
def test_the_causes_name_a_gate_that_changed(
    loaded: Store, before_gate: str | None, gate: str | None, ending: str
) -> None:
    crossed_to_buy(loaded)
    loaded.query("UPDATE score_log SET gate = ? WHERE as_of = ?", [before_gate, BEFORE])
    loaded.query("UPDATE score_log SET gate = ? WHERE as_of = ?", [gate, CROSSED])
    with_steps(loaded, step("rules", 62, 69))

    assert changes(loaded)[0]["causes"] == f"rules +7.0{ending}"


def test_the_steps_of_two_runs_on_one_day_add_up(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, step("price", 62, 63), at=logged_at(CROSSED) - timedelta(hours=5))
    with_steps(loaded, step("price", 63, 63.5), step("peers", 63.5, 69))

    assert changes(loaded)[0]["causes"] == "peers +5.5, price +1.5"


@pytest.mark.parametrize(
    "at",
    [
        pytest.param(logged_at(BEFORE), id="in the log before"),
        pytest.param(logged_at(CROSSED) + timedelta(minutes=1), id="after the crossing"),
    ],
)
def test_a_step_outside_the_two_days_says_nothing_of_the_crossing(
    loaded: Store, at: datetime
) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, step("rules", 62, 69), at=at)

    assert cause(loaded) == (None, None, True)


# ---------------------------------------------------------------- fragility
def test_a_buy_resting_on_one_part_crosses_without_it(loaded: Store, tmp_path: Path) -> None:
    with_notes(loaded, "strengthened")  # thesis +2: 27 of the score's 87.6 points over 50
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)  # buy from 75 (not settled)

    assert fragility(loaded) == {"thesis": True, "peers": False, "strength": False}


def test_a_verdict_that_survives_any_one_part_crosses_nowhere(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded, "open")  # thesis +0.5
    with_industry(loaded, tmp_path)
    with_peers(loaded, 15.0, 18.333, 22.0)  # at the median: a hold of 58

    assert fragility(loaded) == {"thesis": False, "peers": False, "strength": False}


def test_the_score_without_a_part_is_the_score_less_its_points(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded, "strengthened")
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)
    loaded.log_scores()

    (row,) = loaded.query(
        "SELECT f.score_without, s.score FROM score_fragility AS f JOIN scores AS s USING (slug) "
        "WHERE f.part = 'thesis'"
    )

    assert row["score_without"] == pytest.approx(float(str(row["score"])) - 25 * 0.3 * 2 / 0.55)


def test_fragility_is_kept_for_each_logged_day(loaded: Store) -> None:
    crossed_to_buy(loaded)

    rows = loaded.query(
        "SELECT as_of, crosses FROM score_fragility WHERE part = 'peers' ORDER BY as_of"
    )

    # on 16 Dec the buy of 69 rests on the peers part's 6.8 points; on 15 Dec it had none
    assert [(row["as_of"], row["crosses"]) for row in rows] == [(BEFORE, False), (CROSSED, True)]


# ---------------------------------------------------------------- peer sensitivity
def sensitivity(store: Store) -> Row:
    (row,) = store.query("SELECT * FROM peer_sensitivity WHERE slug = 'acme'")
    return row


def test_one_peer_left_out_gives_the_lowest_and_highest_median(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded)
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)  # pairs: 22.222, 25 and 27.222

    row = sensitivity(loaded)

    assert (row["peers"], row["median_low"], row["median_high"]) == (
        3, pytest.approx(22.222), pytest.approx(27.222),
    )  # fmt: skip


def test_the_peer_sensitivity_names_the_peer_behind_each_median(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded)
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)

    row = sensitivity(loaded)

    assert (row["low_without"], row["high_without"]) == ("C", "A")


def test_the_company_is_set_against_each_median(loaded: Store, tmp_path: Path) -> None:
    with_notes(loaded)
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)  # ACME at 18.333

    row = sensitivity(loaded)

    assert (row["relative_low_pct"], row["relative_high_pct"]) == (
        pytest.approx((18.333 / 22.222 - 1) * 100, abs=0.01),
        pytest.approx((18.333 / 27.222 - 1) * 100, abs=0.01),
    )


def test_an_excluded_peer_is_never_left_out(loaded: Store, tmp_path: Path) -> None:
    with_notes(loaded)
    peers = [{"name": n, "yahoo": n} for n in "ABC"]
    with_industry(loaded, tmp_path, peers=[*peers, {"name": "D", "yahoo": "D", "exclude": "x"}])
    with_peers(loaded, 20.0, 24.444, 30.0)
    loaded.upsert_listing_figures([figures("D", 10.0)])

    assert sensitivity(loaded)["median_high"] == pytest.approx(27.222)


def test_a_company_on_the_aggregated_average_has_no_peer_sensitivity(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded)
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0, company=9.0)  # untrusted: no peer comparison

    assert loaded.query("SELECT * FROM peer_sensitivity") == []


# ---------------------------------------------------------------- the research file
def test_the_example_file_has_a_challenge() -> None:
    note = parse_note("acme", EXAMPLE)

    assert [(c.date, c.verdict, c.outcome) for c in note.challenges] == [
        (date(2026, 11, 10), "sell", "stands"),
    ]


@pytest.mark.parametrize(
    ("challenges", "error"),
    [
        pytest.param([a_challenge("2026-12-18", outcome="wrong")], "outcome", id="outcome"),
        pytest.param([a_challenge("2026-12-18", verdict="strong buy")], "verdict", id="verdict"),
        pytest.param([a_challenge("2026-12-18", note="")], "note", id="no-note"),
        pytest.param(
            [a_challenge("2026-12-18"), a_challenge("2026-12-18")], "one a day", id="two-a-day"
        ),
        pytest.param(
            [a_challenge("2026-12-18"), a_challenge("2026-12-17", verdict="hold")],
            "oldest first",
            id="order-of-two-verdicts",
        ),
        pytest.param(
            [a_challenge("2026-12-18"), a_challenge("2026-12-17")], "oldest first", id="order"
        ),
    ],
)
def test_a_bad_challenge_names_the_problem(
    tmp_path: Path, challenges: list[dict[str, object]], error: str
) -> None:
    path = write_note(tmp_path, challenges=challenges)

    with pytest.raises(ProviderError, match=error):
        parse_note("acme", path)


def test_a_day_can_challenge_two_verdicts(loaded: Store, tmp_path: Path) -> None:
    both = [a_challenge("2026-12-18", verdict="hold"), a_challenge("2026-12-18", verdict="buy")]

    loaded.replace_research("acme", [parse_note("acme", write_note(tmp_path, challenges=both))])

    rows = loaded.query("SELECT verdict FROM raw_challenges ORDER BY verdict")
    assert [row["verdict"] for row in rows] == ["buy", "hold"]


@pytest.fixture
def made_before(loaded: Store, settings: Settings) -> Settings:
    """Give a closed store the table as it was, keyed by company and day, with a row in it."""
    with_challenges(loaded, challenged(CROSSED))
    loaded.query("CREATE TABLE as_it_was AS SELECT * FROM raw_challenges")
    loaded.query("ALTER TABLE as_it_was ADD PRIMARY KEY (slug, date)")
    loaded.query("DROP TABLE raw_challenges")
    loaded.query("ALTER TABLE as_it_was RENAME TO raw_challenges")
    loaded.__exit__(None, None, None)
    return settings


def test_a_store_made_before_keeps_its_challenges(made_before: Settings) -> None:
    with Store.open(made_before) as store:
        rows = store.query("SELECT date, verdict FROM raw_challenges")

    assert [tuple(row.values()) for row in rows] == [(CROSSED, "buy")]


def test_a_store_made_before_takes_a_second_verdict_that_day(made_before: Settings) -> None:
    with Store.open(made_before) as store:
        with_challenges(
            store, challenged(CROSSED), challenged(CROSSED).model_copy(update={"verdict": "hold"})
        )

        assert len(store.query("SELECT * FROM raw_challenges")) == 2


def test_a_reload_replaces_the_challenges(loaded: Store) -> None:
    with_challenges(loaded, challenged(date(2026, 12, 17)), challenged(date(2026, 12, 18)))
    with_challenges(loaded, challenged(date(2026, 12, 19), "fragile"))

    found = loaded.query("SELECT slug, date, verdict, outcome, note FROM raw_challenges")

    assert found == [
        {"slug": "acme", "date": date(2026, 12, 19), "verdict": "buy", "outcome": "fragile",
         "note": "The case."},
    ]  # fmt: skip


def test_deleting_a_company_drops_its_challenges(loaded: Store) -> None:
    with_challenges(loaded, challenged(CROSSED))

    loaded.delete_company("acme")

    assert loaded.query("SELECT * FROM raw_challenges") == []


# ---------------------------------------------------------------- signals
def test_a_crossing_stands_as_challenge_due(loaded: Store) -> None:
    crossed_to_buy(loaded)

    assert score_signals(loaded) == [("challenge_due", CROSSED, True)]


def test_challenge_due_says_what_moved(loaded: Store) -> None:
    crossed_to_buy(loaded)

    (row,) = loaded.query("SELECT title FROM signals WHERE kind = 'challenge_due'")

    assert row["title"] == CHALLENGE_DUE


@pytest.mark.parametrize(
    ("on", "kinds"),
    [
        pytest.param(BEFORE, [("challenge_due", CROSSED, True)], id="before-the-crossing"),
        pytest.param(CROSSED, [], id="on-its-day"),
        pytest.param(TODAY, [], id="after-it"),
    ],
)
def test_a_challenge_dated_on_or_after_the_crossing_clears_it(
    loaded: Store, on: date, kinds: list[tuple[object, ...]]
) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(on))

    assert score_signals(loaded) == kinds


def test_a_challenge_of_the_verdict_before_leaves_the_new_one_due(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(TODAY).model_copy(update={"verdict": "hold"}))

    assert score_signals(loaded) == [("challenge_due", CROSSED, True)]


def test_challenge_due_says_whose_change_it_was(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, step("company", 62, 64.9), step("peers", 64.9, 66))

    (row,) = loaded.query("SELECT title FROM signals WHERE kind = 'challenge_due'")

    assert row["title"] == (
        "Verdict moved from hold to buy on 16 Dec 2026 because of its peers, with most points "
        "from the company (peers +6.8 points); no bear-case review since"
    )


def test_a_change_of_our_rules_is_an_event_and_asks_for_no_review(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, step("rules", 62, 69))

    assert score_signals(loaded) == [("verdict_moved", CROSSED, False)]


def test_a_verdict_that_asks_for_no_review_says_why(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_steps(loaded, step("rules", 62, 69))

    (row,) = loaded.query("SELECT title FROM signals WHERE kind = 'verdict_moved'")

    assert row["title"] == (
        "Verdict moved from hold to buy because of a change of the score's rules; no bear-case "
        "review needed"
    )


def test_only_the_latest_crossing_waits_for_a_challenge(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(CROSSED))
    log_day(loaded, TODAY, 60.0, "hold", thesis=1.0, peers=0.0, strength=0.5)

    assert score_signals(loaded) == [("challenge_due", TODAY, True)]


@pytest.mark.parametrize(
    ("outcome", "kinds"),
    [
        pytest.param("fragile", [("verdict_fragile", CROSSED, True)], id="fragile"),
        pytest.param("artefact", [("verdict_fragile", CROSSED, True)], id="artefact"),
        pytest.param("stands", [], id="stands"),
    ],
)
def test_a_challenge_that_finds_the_verdict_fragile_keeps_it_in_view(
    loaded: Store, outcome: ChallengeOutcome, kinds: list[tuple[object, ...]]
) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(TODAY, outcome))

    assert score_signals(loaded) == kinds


def test_the_latest_challenge_decides(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(CROSSED, "fragile"), challenged(TODAY, "stands"))

    assert score_signals(loaded) == []


def test_verdict_fragile_gives_the_outcome_and_the_note(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(TODAY, "artefact"))

    (row,) = loaded.query("SELECT title FROM signals WHERE kind = 'verdict_fragile'")

    assert row["title"] == (
        "The bear-case review of 18 Dec 2026 found the buy an artefact: The case."
    )


def test_both_signals_come_through_the_tool(loaded: Store) -> None:
    crossed_to_buy(loaded)
    euro_co = ResearchNote(
        slug="euro-co", thesis="t", reviews=(), grounds=(), checks=(), events=(),
        challenges=(challenged(TODAY, "fragile").model_copy(update={"slug": "euro-co"}),),
    )  # fmt: skip
    loaded.replace_research("euro-co", [euro_co])
    loaded.query(
        "INSERT INTO score_log SELECT as_of, 'euro-co', score, verdict, gate, coverage_pct, held, "
        "buy_from, sell_to, logged_at, ruleset FROM score_log WHERE slug = 'acme'"
    )

    rows = signals_of(loaded, SignalFilter(category="score", days=1, ahead=0), TODAY)

    assert [(r["slug"], r["kind"]) for r in rows] == [
        ("acme", "challenge_due"), ("euro-co", "verdict_fragile"),
    ]  # fmt: skip


# ---------------------------------------------------------------- the score tool
def test_the_score_tool_shows_what_changed_the_verdict(loaded: Store) -> None:
    with_notes(loaded)
    crossed_to_buy(loaded)
    with_steps(loaded, step("price", 62, 69))

    change = cast("Row", score_of(loaded, "acme")["verdict_change"])

    assert (change["before_verdict"], change["verdict"], change["because"]) == (
        "hold", "buy", "its price",
    )  # fmt: skip


def test_the_score_tool_shows_the_review_that_answers_the_change(loaded: Store) -> None:
    crossed_to_buy(loaded)
    with_challenges(loaded, challenged(CROSSED, "fragile"))

    change = cast("Row", score_of(loaded, "acme")["verdict_change"])

    assert (change["reviewed"], change["outcome"], change["note"]) == (
        CROSSED.isoformat(), "fragile", "The case.",
    )  # fmt: skip


def test_the_score_tool_shows_no_change_for_a_verdict_that_held(loaded: Store) -> None:
    with_notes(loaded)

    assert score_of(loaded, "acme")["verdict_change"] is None


def test_the_score_tool_shows_how_fragile_the_score_is(loaded: Store, tmp_path: Path) -> None:
    with_notes(loaded, "strengthened")
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)
    loaded.log_scores()

    detail = score_of(loaded, "acme")

    fragile = cast("list[Row]", detail["fragility"])
    assert [(row["part"], row["crosses"]) for row in fragile] == [
        ("thesis", True), ("peers", False), ("strength", False),
    ]  # fmt: skip


def test_the_score_tool_shows_how_far_one_peer_moves_the_median(
    loaded: Store, tmp_path: Path
) -> None:
    with_notes(loaded, "strengthened")
    with_industry(loaded, tmp_path)
    with_peers(loaded, 20.0, 24.444, 30.0)

    detail = score_of(loaded, "acme")

    assert cast("Row", detail["peer_sensitivity"])["high_without"] == "A"
