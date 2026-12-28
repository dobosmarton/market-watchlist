"""Which industry files need attention before a round."""

from __future__ import annotations

from datetime import date

import pytest

from wl.rounds.industry_files import flags

TODAY = date(2030, 3, 15)
FRESH = {"reviewed": "2030-01-10"}
PEER = {"yahoo": "WAG.DE", "reported": {"period_end": "2029-12-31"}}
INDUSTRY = {
    "sector": "industrials", "metric": "ev_ebitda", "long_term": FRESH, "hype": FRESH,
    "peers": [PEER],
}  # fmt: skip


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param({}, [], id="nothing to do"),
        pytest.param({"sector": None}, ["no sector"], id="no sector"),
        pytest.param(
            {"hype": {"reviewed": "2029-12-01"}}, ["hype reviewed 2029-12-01"], id="old reading"
        ),
        pytest.param({"long_term": {}}, ["long_term reviewed None"], id="no reading"),
        pytest.param(
            {"peers": [{"yahoo": "WAG.DE"}]}, ["no report figures: WAG.DE"], id="no figures"
        ),
        pytest.param({"peers": [{"yahoo": "WAG.DE", "exclude": "Tiny"}]}, [], id="excluded"),
        pytest.param(
            {"metric": "price_cash", "peers": [{"yahoo": "WAG.DE"}]}, [], id="latest quarter"
        ),
        pytest.param(
            {"peers": [{"yahoo": "WAG.DE", "reported": {"period_end": "2028-12-13"}}]},
            ["newer report likely: WAG.DE (2028-12-13)"],
            id="old report",
        ),
    ],
)
def test_an_industry_file_is_flagged_for(change: dict[str, object], expected: list[str]) -> None:
    assert flags({**INDUSTRY, **change}, TODAY) == expected
