"""Read values whose type only the file or the query knows: YAML and JSON fields, store rows.

The readers of a file's fields are lenient (a missing or odd field is empty, and the caller says
what that means); the readers of a store row are strict, since a wrong type there is a bug.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, TypeIs

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

BILLION, MILLION = 1e9, 1e6

type Fields = Mapping[str, object]


# ---------------------------------------------------------------- a file's fields
def is_mapping(value: object) -> TypeIs[Mapping[object, object]]:
    return isinstance(value, Mapping)


def is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def mapping(value: object) -> Fields:
    """Return a mapping with text keys, and an empty one for anything else."""
    if not is_mapping(value):
        return {}
    return {str(key): item for key, item in value.items()}


def items(value: object) -> list[object]:
    return list(value) if is_list(value) else []


def mappings(value: object) -> list[Fields]:
    """Return the mappings in a list, and none for anything else."""
    return [mapping(item) for item in items(value) if is_mapping(item)]


def yaml_fields(path: Path) -> Fields:
    """Return the fields of a YAML file, and none when it holds something else."""
    return mapping(yaml.safe_load(path.read_text(encoding="utf-8")))


def text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


# ---------------------------------------------------------------- a store row's columns
def text(row: Fields, key: str) -> str:
    value = row[key]
    if not isinstance(value, str):
        msg = f"{key} is not text: {value!r}"
        raise TypeError(msg)
    return value


def optional_text(row: Fields, key: str) -> str | None:
    return None if row[key] is None else text(row, key)


def day(row: Fields, key: str) -> date:
    value = row[key]
    if not isinstance(value, date):
        msg = f"{key} is not a date: {value!r}"
        raise TypeError(msg)
    return value


def optional_day(row: Fields, key: str) -> date | None:
    return None if row[key] is None else day(row, key)


def number(row: Fields, key: str) -> float:
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        msg = f"{key} is not a number: {value!r}"
        raise TypeError(msg)
    return float(value)


def optional_number(row: Fields, key: str) -> float | None:
    return None if row[key] is None else number(row, key)


def rounded(row: Fields, key: str, digits: int = 2) -> float | None:
    value = optional_number(row, key)
    return None if value is None else round(value, digits)


def by_slug[R: Fields](rows: Iterable[R]) -> dict[str, tuple[R, ...]]:
    """Group rows by their company, each group in the rows' order."""
    groups: dict[str, list[R]] = {}
    for row in rows:
        groups.setdefault(text(row, "slug"), []).append(row)
    return {slug: tuple(group) for slug, group in groups.items()}
