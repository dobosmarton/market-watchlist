"""When each check is answered: with the results of the period it names, on a day, or undated."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

from wl.models import CalendarEvent, Check
from wl.rounds.values import optional_day, optional_text
from wl.sources.research import parse_note

from .conftest import ROOT

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wl.store import Store

YEAR_END = date(2026, 12, 31)
QUARTER_END = date(2026, 9, 30)
Q3_REPORT = date(2026, 11, 5)
Q4_REPORT = date(2027, 2, 11)


class Answer(NamedTuple):
    """What the mart says of one check."""

    date: date | None
    answered_by: str | None
    estimated: bool | None


def yahoo(day: date) -> CalendarEvent:
    """Return a report's date as Yahoo estimates it."""
    return CalendarEvent(
        slug="acme", source="yahoo", kind="results", date=day, title="Results", confirmed=False,
        url=None,
    )  # fmt: skip


def confirmed(day: date) -> CalendarEvent:
    """Return a report's date in our notes, as the company confirmed it."""
    return yahoo(day).model_copy(update={"source": "research", "confirmed": True})


def check(
    check_id: str = "orders", *, due: date | None = None, results_for: date | None = None
) -> Check:
    return Check(
        slug="acme", id=check_id, added=date(2026, 10, 10), question="Do orders grow?", due=due,
        results_for=results_for, status="open", result=None, judged=None,
    )  # fmt: skip


def store_dates(
    store: Store, checks: Sequence[Check], events: Sequence[CalendarEvent] = ()
) -> None:
    """Give ACME these checks and these dates, Yahoo's and those of its research file."""
    note = parse_note("acme", ROOT / "research.example" / "acme.yaml")
    of_file = tuple(e for e in events if e.source == "research")
    store.replace_research(
        "acme", [note.model_copy(update={"checks": tuple(checks), "events": of_file})]
    )
    of_yahoo = [e for e in events if e.source == "yahoo"]
    store.replace_upcoming_calendar("acme", "yahoo", of_yahoo, date(2026, 1, 1))


def answer(store: Store, check_id: str = "orders") -> Answer:
    (row,) = store.query(
        "SELECT date, answered_by, estimated FROM check_dates WHERE id = ?", [check_id]
    )
    return Answer(
        date=optional_day(row, "date"),
        answered_by=optional_text(row, "answered_by"),
        estimated=cast("bool | None", row["estimated"]),
    )


# ---------------------------------------------------------------- one check
def test_a_check_takes_the_report_of_its_period_not_the_next_one_out(listed: Store) -> None:
    # written in October about the fourth quarter, before the third quarter's report
    store_dates(listed, [check(results_for=YEAR_END)], [yahoo(Q3_REPORT), yahoo(Q4_REPORT)])
    assert answer(listed) == Answer(Q4_REPORT, "results", estimated=True)


def test_a_confirmed_report_is_no_estimate(listed: Store) -> None:
    announced = date(2027, 2, 12)
    dates = [yahoo(Q4_REPORT), confirmed(announced)]
    store_dates(listed, [check(results_for=YEAR_END)], dates)
    assert answer(listed) == Answer(announced, "results", estimated=False)


def test_a_report_that_slipped_moves_its_checks(listed: Store) -> None:
    slipped = date(2027, 2, 25)  # Yahoo's first date passed and stays in the store
    store_dates(listed, [check(results_for=YEAR_END)], [yahoo(Q4_REPORT), yahoo(slipped)])
    assert answer(listed).date == slipped


@pytest.mark.parametrize(
    "report",
    [
        pytest.param(YEAR_END, id="on the period's last day"),
        pytest.param(date(2027, 5, 6), id="more than 120 days after the period"),
    ],
)
def test_a_report_of_another_period_answers_nothing(listed: Store, report: date) -> None:
    store_dates(listed, [check(results_for=YEAR_END)], [yahoo(report)])
    assert answer(listed) == Answer(None, "results", None)


def test_a_fixed_day_stays_whatever_the_calendar_says(listed: Store) -> None:
    deadline = date(2027, 3, 31)
    store_dates(listed, [check(due=deadline)], [yahoo(Q4_REPORT)])
    assert answer(listed) == Answer(deadline, "day", estimated=False)


def test_a_check_that_waits_for_news_has_no_date(listed: Store) -> None:
    store_dates(listed, [check()], [yahoo(Q4_REPORT)])
    assert answer(listed) == Answer(None, None, None)


# ---------------------------------------------------------------- a company's next answers
def test_a_company_says_when_its_next_checks_are_answered(listed: Store) -> None:
    checks = [
        check("orders", results_for=YEAR_END), check("margin", results_for=YEAR_END),
        check("target", due=date(2027, 3, 3)), check("claim"),
    ]  # fmt: skip
    store_dates(listed, checks, [yahoo(Q4_REPORT)])
    (row,) = listed.query(
        "SELECT open_checks, next_check_due, next_check_estimated, next_checks, undated_checks "
        "FROM research"
    )
    assert tuple(row.values()) == (4, Q4_REPORT, True, 2, 1)


def test_the_checks_of_one_report_are_one_signal(listed: Store) -> None:
    checks = [check("orders", results_for=YEAR_END), check("margin", results_for=YEAR_END)]
    store_dates(listed, checks, [yahoo(Q4_REPORT)])
    rows = listed.query("SELECT date, title, value FROM signals WHERE kind = 'check_due'")
    assert [tuple(row.values()) for row in rows] == [
        (Q4_REPORT, "2 checks due with the results: margin, orders", 2.0)
    ]


def test_each_check_with_its_own_day_is_a_signal(listed: Store) -> None:
    day = date(2027, 3, 3)
    store_dates(listed, [check("target", due=day), check("buyback", due=day)])
    rows = listed.query("SELECT title FROM signals WHERE kind = 'check_due'")
    assert [row["title"] for row in rows] == ["Check due: Do orders grow?"] * 2
