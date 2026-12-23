from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from wl.marts import TRANSFORM_DIR, build_marts
from wl.store import Store

from .conftest import one

if TYPE_CHECKING:
    from wl.settings import Settings

MODELS = sorted((Path(str(TRANSFORM_DIR)) / "models").glob("*.sql"))


def test_external_models_match_the_store_tables(store: Store) -> None:
    declared = yaml.safe_load((TRANSFORM_DIR / "external_models.yaml").read_text())
    for model in declared:
        schema, table = model["name"].split(".")
        rows = store.query(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position",
            [schema, table],
        )
        assert {row["column_name"]: row["data_type"] for row in rows} == model["columns"], table


def test_rebuilding_unchanged_models_keeps_the_marts(store: Store, settings: Settings) -> None:
    store.sync_companies([])
    build_marts(settings)
    with Store.open(settings) as reopened:
        assert one(reopened, "SELECT count(*) FROM marts.valuation") == (0,)


@pytest.mark.parametrize("model", MODELS, ids=[path.stem for path in MODELS])
def test_a_model_names_each_mart_once(model: Path) -> None:
    """DuckDB plans a view again at every mention, with all the views below it."""
    code = re.sub(r"--.*", "", model.read_text(encoding="utf-8"))
    named = Counter(re.findall(r"\b(?:FROM|JOIN)\s+marts\.(\w+)", code))
    assert [mart for mart, times in named.items() if times > 1] == []
