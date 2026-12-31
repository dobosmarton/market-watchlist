"""What each step of a refresh did to the scores, and whose change it was."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from typing import TYPE_CHECKING

import pytest
import structlog

from wl import pipeline
from wl.pipeline import CAUSE_OF, Job, RunReport
from wl.score_steps import Change, Reading, StepLog, read_scores, whose_change
from wl.store import Store

from .conftest import with_industry, with_notes
from .test_scores import with_peers

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

    from wl.config import Watchlist
    from wl.models import StepCause
    from wl.settings import Settings

HELD_AT = 60.0
YEAR_END = date(2025, 12, 31)
READ = Reading(
    score=HELD_AT, verdict="hold", gate=None, buy_from=75.0,
    period_end=YEAR_END, fiscal_year_end=YEAR_END, multiple=10.0, compared_with=12.0,
)  # fmt: skip


# ---------------------------------------------------------------- helpers
def steps_of(store: Store) -> list[tuple[object, ...]]:
    rows = store.query(
        "SELECT step, cause FROM score_steps WHERE slug = 'acme' ORDER BY run_at, seq"
    )
    return [tuple(row.values()) for row in rows]


def scored(store: Store, tmp_path: Path) -> None:
    """Give ACME a view and an industry, so it has a score, and log it as a refresh would."""
    with_notes(store, "open")
    with_industry(store, tmp_path)
    with_peers(store, 15.0, 18.333, 22.0)
    store.log_scores()


def raise_price(store: Store) -> None:
    store.query("UPDATE raw_prices SET close = close * 2")
    store.query("UPDATE raw_listing_figures SET market_cap = market_cap * 2 WHERE slug = 'acme'")


def reads(monkeypatch: pytest.MonkeyPatch, found: dict[str, Reading]) -> None:
    """Let the next readings find these scores, whatever the marts say."""

    def read(_store: Store) -> dict[str, Reading]:
        return found

    monkeypatch.setattr("wl.score_steps.read_scores", read)


class _Step:
    """A job that changes the store its own way and fetches nothing."""

    def __init__(self, job: Job, change: Callable[[], object]) -> None:
        self._job, self._change = job, change

    def run(self, watchlist: Watchlist) -> RunReport:  # noqa: ARG002  (it has no companies)
        self._change()
        return RunReport(self._job)


# ---------------------------------------------------------------- whose change it was
def test_every_job_has_a_cause() -> None:
    assert set(CAUSE_OF) == set(Job)


@pytest.mark.parametrize(
    ("cause", "after", "expected"),
    [
        pytest.param("figures", READ, "figures", id="figures for a past period"),
        pytest.param(
            "figures", replace(READ, period_end=date(2026, 3, 31)), "company", id="a new quarter"
        ),
        pytest.param(
            "figures", replace(READ, fiscal_year_end=date(2026, 12, 31)), "company",
            id="a new annual report",
        ),
        pytest.param("peers", replace(READ, compared_with=15.0), "peers", id="the peers moved"),
        pytest.param("peers", replace(READ, multiple=13.0), "price", id="its own multiple moved"),
        pytest.param(
            "peers", replace(READ, multiple=10.5, compared_with=15.0), "peers",
            id="the peers moved further",
        ),
        pytest.param("peers", replace(READ, multiple=None), "price", id="its own multiple went"),
        pytest.param("rules", replace(READ, period_end=date(2026, 3, 31)), "rules", id="rules"),
    ],
)  # fmt: skip
def test_a_steps_cause(cause: StepCause, after: Reading, expected: StepCause) -> None:
    assert whose_change(cause, Change("acme", READ, after)) == expected


def test_a_companys_first_figures_are_its_own() -> None:
    before = replace(READ, period_end=None, fiscal_year_end=None)

    assert whose_change("figures", Change("acme", before, READ)) == "company"


# ---------------------------------------------------------------- the log of one run
def test_a_step_that_moves_nothing_is_not_logged(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)

    StepLog.start(loaded).record(loaded, "prices", "price")

    assert steps_of(loaded) == []


def test_a_step_is_logged_with_the_score_before_and_after(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    before = read_scores(loaded)["acme"]
    steps = StepLog.start(loaded)

    with_notes(loaded, "weakened")
    steps.record(loaded, "research", "company")

    (row,) = loaded.query("SELECT score_before, score_after FROM score_steps")
    after = read_scores(loaded)["acme"]
    assert tuple(row.values()) == pytest.approx((before.score, after.score))


def test_a_moved_buy_line_is_logged_though_the_score_stands(
    loaded: Store, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)
    now = read_scores(loaded)["acme"]
    settled = {"acme": replace(now, buy_from=65.0, verdict="buy")}
    reads(monkeypatch, settled)

    steps.record(loaded, "financials", "figures")

    (row,) = loaded.query("SELECT buy_from_before, buy_from_after, verdict_after FROM score_steps")
    assert tuple(row.values()) == (75.0, 65.0, "buy")


def test_a_difference_of_rounding_is_not_logged(
    loaded: Store, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)
    now = read_scores(loaded)["acme"]
    rounded = {"acme": replace(now, score=now.score + 1e-13)}
    reads(monkeypatch, rounded)

    steps.record(loaded, "fx", "price")

    assert steps_of(loaded) == []


def test_a_change_between_two_runs_is_untraced(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    with_notes(loaded, "weakened")

    StepLog.start(loaded)

    assert steps_of(loaded) == [("between runs", "untraced")]


def test_a_change_a_step_logged_is_not_logged_again_by_the_next_run(
    loaded: Store, tmp_path: Path
) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)
    with_notes(loaded, "weakened")
    steps.record(loaded, "rebuild", "rules")  # a build on its own logs no day's scores

    StepLog.start(loaded)

    assert steps_of(loaded) == [("rebuild", "rules")]


def test_a_company_with_no_score_on_file_has_no_step(loaded: Store, tmp_path: Path) -> None:
    with_notes(loaded)
    with_industry(loaded, tmp_path)
    with_peers(loaded, 15.0, 18.333, 22.0)

    StepLog.start(loaded)

    assert steps_of(loaded) == []


@contextmanager
def unreadable_marts(store: Store) -> Generator[None]:
    """Take away a table the marts read, as a refresh with a changed schema might."""
    store.query("ALTER TABLE raw_reviews RENAME TO reviews_away")
    yield
    store.query("ALTER TABLE reviews_away RENAME TO raw_reviews")


def test_a_reading_that_fails_is_a_warning(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)

    with unreadable_marts(loaded), structlog.testing.capture_logs() as logs:
        steps.record(loaded, "research", "company")

    assert [(entry["event"], entry["log_level"]) for entry in logs] == [
        ("score_steps.unread", "warning")
    ]


def test_a_reading_that_fails_leaves_the_next_step_untraced(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)
    with_notes(loaded, "weakened")

    with unreadable_marts(loaded):
        steps.record(loaded, "research", "company")
    steps.record(loaded, "trades", "trade")

    assert steps_of(loaded) == [("trades", "untraced")]


def test_the_step_after_an_untraced_one_has_its_cause_again(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    steps = StepLog.start(loaded)
    with unreadable_marts(loaded):
        steps.record(loaded, "prices", "price")
    steps.record(loaded, "filings", "untraced")

    with_notes(loaded, "weakened")
    steps.record(loaded, "research", "company")

    assert steps_of(loaded) == [("research", "company")]


def test_a_company_that_leaves_keeps_its_steps(loaded: Store, tmp_path: Path) -> None:
    scored(loaded, tmp_path)
    with_notes(loaded, "weakened")
    StepLog.start(loaded)

    loaded.delete_company("acme")

    assert steps_of(loaded) == [("between runs", "untraced")]


# ---------------------------------------------------------------- a whole refresh
@pytest.fixture
def refreshed(
    loaded: Store,
    settings: Settings,
    watchlist: Watchlist,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Settings:
    """Run a refresh whose research weakens ACME's view, whose price doubles, then a rebuild."""
    scored(loaded, tmp_path)
    loaded.__exit__(None, None, None)

    def jobs(store: Store, *_args: object) -> dict[Job, _Step]:
        return {
            Job.PRICES: _Step(Job.PRICES, lambda: raise_price(store)),
            Job.FILINGS: _Step(Job.FILINGS, lambda: None),
            Job.RESEARCH: _Step(Job.RESEARCH, lambda: with_notes(store, "weakened")),
        }

    def build(built: Settings) -> None:
        with Store.open(built) as store:  # stands in for a model whose rule changed
            with_notes(store, "strengthened")

    monkeypatch.setattr(pipeline, "build_jobs", jobs)
    monkeypatch.setattr(pipeline, "build_marts", build)
    pipeline.run_refresh(settings, watchlist)
    return settings


def test_a_refresh_logs_each_job_that_moved_a_score_then_the_rebuild(refreshed: Settings) -> None:
    with Store.open(refreshed) as store:
        assert steps_of(store) == [
            ("prices", "price"), ("research", "company"), ("rebuild", "rules"),
        ]  # fmt: skip


def test_a_runs_steps_add_up_to_its_whole_move(refreshed: Settings) -> None:
    with Store.open(refreshed) as store:
        (row,) = store.query(
            "SELECT sum(score_after - score_before) AS steps, "
            "arg_max(score_after, (run_at, seq)) - arg_min(score_before, (run_at, seq)) AS whole "
            "FROM score_steps"
        )

    assert row["steps"] == pytest.approx(row["whole"])


def test_a_first_build_logs_no_step(settings: Settings, watchlist: Watchlist) -> None:
    with Store.open(settings) as store:
        store.sync_companies(watchlist.companies)

    pipeline.rebuild(settings)

    with Store.open(settings, read_only=True) as store:
        assert (store.has_mart("scores"), steps_of(store)) == (True, [])
