"""The gate on the verifiers' verdicts, over hand-made claims of a made-up company (ACME)."""

import pytest

from wl.rounds import verdicts as cv

RELEASE = "https://ir.acme.example/q4-release"
REPORT = "https://ir.acme.example/q4-report"
SUMMARY = "https://forum.example.org/acme-call"
SKIPPED = {"figure": "52-week", "verdict": "skipped", "found": "watchlist-data", "url": ""}


def claim(
    claim_id: str, text: str, figures: list[str], *, sample: bool = True
) -> dict[str, object]:
    return {
        "id": claim_id, "part": "Reported evidence", "text": text, "figures": figures,
        "urls": [RELEASE], "source_class": "primary", "sample": sample, "checked": [],
    }  # fmt: skip


def store_claim(given: str) -> dict[str, object]:
    text = "NYSE close $21.00 on 2030-03-14 (watchlist-data)."
    found = "store close 21.00 on 2030-03-14"
    figures = ["$21.00", "2030-03-14"]
    return {**claim("acme-4", text, figures, sample=False), "verdict": given, "found": found}


SAMPLED = [
    claim("acme-1", "Q4 revenue $120.5m, up 4.2%.", ["$120.5m", "4.2%"]),
    claim("acme-2", "2030-03-12: Example Bank raised its target to $30.", ["2030-03-12", "$30"]),
    claim("acme-3", "Order intake of 1,200 units.", ["1,200 units"], sample=False),
]


def claims_file(**changes: object) -> dict[str, object]:
    """Return a claims file as the claims step writes it: two sampled claims, a store check."""
    return {
        "slug": "acme", "company": "ACME Corp (ACME)", "round": "2030-03-15",
        "previous_review": "2030-03-08", "window_start": "2030-03-07", "held": False,
        "view_moved": False, "omission_sweep": False, "judged_checks": [],
        "review_source_url": RELEASE, "review_source_class": "primary",
        "primary_source": [RELEASE], "claims": [*SAMPLED, store_claim("confirmed")],
        **changes,
    }  # fmt: skip


def figure(
    name: str, given: str = "confirmed", found: str = "", url: str = RELEASE
) -> dict[str, object]:
    return {"figure": name, "verdict": given, "found": found, "url": url}


def entry(claim_id: str, *figures: dict[str, object]) -> dict[str, object]:
    return {"id": claim_id, "figures": list(figures)}


def verdicts_file(*entries: dict[str, object], **changes: object) -> dict[str, object]:
    return {"slug": "acme", "verdicts": list(entries), "omissions": [], **changes}


ACME_2 = entry("acme-2", figure("2030-03-12"), figure("$30"))
CLEAN_ENTRIES = [entry("acme-1", figure("$120.5m"), figure("4.2%")), ACME_2]
CLEAN = verdicts_file(*CLEAN_ENTRIES)


def revenue(given: str, found: str = "") -> dict[str, object]:
    """Return the verdicts file with acme-1's 4.2% given a verdict, the rest confirmed."""
    return verdicts_file(entry("acme-1", figure("$120.5m"), figure("4.2%", given, found)), ACME_2)


def judged(claims: object, verdicts: object) -> cv.PageResult:
    return cv.judge(cv.read_claims(claims), cv.read_verdicts(verdicts))


def test_a_clean_page_passes() -> None:
    assert judged(claims_file(), CLEAN).failures == ()


def test_a_claim_without_an_entry_blocks_the_round() -> None:
    given = verdicts_file(entry("acme-1", figure("$120.5m"), figure("4.2%")))
    assert judged(claims_file(), given).failures == ("acme-2 has no verdict",)


def test_a_figure_without_a_verdict_blocks_the_round() -> None:
    given = verdicts_file(entry("acme-1", figure("$120.5m")), ACME_2)
    assert judged(claims_file(), given).failures == ("acme-1 has no verdict for 4.2%",)


def test_a_page_without_a_verdicts_file_blocks_the_round() -> None:
    assert judged(claims_file(), None).failures == (
        "acme-1 has no verdict",
        "acme-2 has no verdict",
    )


def test_a_sweep_page_without_a_verdicts_file_lacks_its_sweep() -> None:
    result = judged(claims_file(omission_sweep=True), None)
    assert "the omission sweep is not reported" in result.failures


def test_a_page_with_nothing_sampled_needs_no_verdicts_file() -> None:
    assert judged(claims_file(claims=[store_claim("confirmed")]), None).failures == ()


def test_figures_the_claims_step_judged_need_no_entry() -> None:
    prefilled = {**claim("acme-5", "52-week range (watchlist-data).", ["52-week"])}
    prefilled["checked"] = [SKIPPED]
    assert judged(claims_file(claims=[*SAMPLED, prefilled]), CLEAN).failures == ()


@pytest.mark.parametrize(
    ("first", "second", "worst"),
    [
        pytest.param("confirmed", "differs", "differs", id="differs"),
        pytest.param("weak_source", "not_found", "not_found", id="not found"),
        pytest.param("unreachable", "weak_source", "weak_source", id="weak source"),
        pytest.param("uncited", "unreachable", "unreachable", id="unreachable"),
        pytest.param("skipped", "uncited", "uncited", id="uncited"),
        pytest.param("confirmed", "skipped", "skipped", id="skipped"),
        pytest.param("confirmed", "confirmed", "confirmed", id="confirmed"),
    ],
)
def test_a_claim_takes_the_worst_verdict_of_its_figures(
    first: str, second: str, worst: str
) -> None:
    given = verdicts_file(entry("acme-1", figure("$120.5m", first), figure("4.2%", second)))
    counts = judged(claims_file(claims=SAMPLED[:1]), given).counts
    assert [verdict for verdict, count in counts.items() if count] == [worst]


def test_a_differing_figure_blocks_the_round() -> None:
    assert judged(claims_file(), revenue("differs", "up 4.0%")).failures == ("acme-1 differs",)


def test_a_differing_store_close_blocks_the_round() -> None:
    claims = claims_file(claims=[*SAMPLED, store_claim("differs")])
    assert judged(claims, CLEAN).failures == ("acme-4 differs",)


@pytest.mark.parametrize(
    "given",
    [
        pytest.param("not_found", id="not found"),
        pytest.param("weak_source", id="weak source"),
        pytest.param("unreachable", id="unreachable"),
        pytest.param("uncited", id="uncited"),
        pytest.param("skipped", id="skipped"),
    ],
)
def test_a_figure_not_confirmed_otherwise_does_not_block(given: str) -> None:
    assert judged(claims_file(), revenue(given)).failures == ()


def test_a_figure_not_confirmed_is_listed_with_what_the_source_said() -> None:
    result = judged(claims_file(), revenue("uncited", "Revenue rose 4.2%"))
    assert result.problems == (
        (
            "acme-1 uncited: Q4 revenue $120.5m, up 4.2%.\n"
            f'      4.2% uncited: "Revenue rose 4.2%" {RELEASE}'
        ),
    )


def test_a_claim_whose_worst_figure_is_skipped_is_not_listed() -> None:
    assert judged(claims_file(), revenue("skipped", "own arithmetic")).problems == ()


def test_a_figure_verdict_outside_the_seven_is_an_error() -> None:
    assert judged(claims_file(), revenue("probably")).failures == (
        "acme-1 has no verdict for 4.2%",
        (
            "verdicts file: acme-1 4.2% has verdict 'probably', not one of differs, "
            "not_found, weak_source, unreachable, uncited, skipped, confirmed"
        ),
    )


def test_an_entry_with_one_verdict_for_the_claim_is_an_error() -> None:
    old: dict[str, object] = {"id": "acme-1", "verdict": "confirmed", "url": RELEASE}
    assert judged(claims_file(), verdicts_file(old, ACME_2)).failures == (
        "acme-1 has no verdict",
        "verdicts file: acme-1 has no figures list",
    )


def test_a_sweep_page_without_omissions_blocks_the_round() -> None:
    given = {"slug": "acme", "verdicts": CLEAN_ENTRIES}
    assert judged(claims_file(omission_sweep=True), given).failures == (
        "the omission sweep is not reported",
    )


def test_omissions_are_listed() -> None:
    found = {"date": "2030-03-10", "what": "A class action was filed.", "url": RELEASE}
    given = {**CLEAN, "omissions": [found]}
    assert judged(claims_file(omission_sweep=True), given).omissions == (
        cv.Omission("2030-03-10", "A class action was filed.", RELEASE),
    )


def test_a_check_judged_on_a_weak_source_is_named() -> None:
    claims = claims_file(
        judged_checks=["q4-orders"], review_source_url=SUMMARY, review_source_class="weak"
    )
    assert judged(claims, CLEAN).weak_checks == ("q4-orders",)


def test_a_check_judged_on_a_primary_source_is_not_named() -> None:
    assert judged(claims_file(judged_checks=["q4-orders"]), CLEAN).weak_checks == ()


def test_a_verdict_for_an_unknown_claim_is_noted() -> None:
    given = verdicts_file(*CLEAN_ENTRIES, entry("acme-9"))
    assert judged(claims_file(), given).notes == ("verdict for acme-9, which is no claim",)


def test_a_verdict_for_an_unknown_figure_is_noted() -> None:
    given = verdicts_file(
        entry("acme-1", figure("$120.5m"), figure("4.2%"), figure("$121m")), ACME_2
    )
    assert judged(claims_file(), given).notes == ("acme-1 has no figure '$121m'",)


def test_the_page_line_counts_the_sampled_claims_by_verdict() -> None:
    assert cv.report(judged(claims_file(), revenue("uncited")))[0] == (
        "acme      sampled   2: uncited 1, confirmed 1; store confirmed"
    )


def test_a_differing_store_close_is_listed_with_the_stores_figure() -> None:
    claims = claims_file(claims=[*SAMPLED, store_claim("differs")])
    assert judged(claims, CLEAN).problems == (
        (
            "acme-4 differs: NYSE close $21.00 on 2030-03-14 (watchlist-data).\n"
            "      store: store close 21.00 on 2030-03-14"
        ),
    )
