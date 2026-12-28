"""The pages as Notion takes them: their links, and which ones changed."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from wl.rounds.notion import NotionPages, company_text, export, guide_text

from .conftest import put

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Workspace

ADDRESSES = {
    "companies": {"acme.md": {"id": "aa-11"}, "euro-co.md": {"id": "bb-22"}},
    "template": {"id": "cc-33"},
    "exhibits": {"id": "dd-44"},
}
PAGES = NotionPages.model_validate(ADDRESSES)
EXHIBITS = (
    "Store chart images, source data and other exhibits in [`assets/acme/`](../assets/acme/). "
    "See the [exhibit guide](../assets/README.md) for naming and source notes."
)
PAGE = f"# ACME Corp\n\nCompetes with [Euro Co](euro-co.md) for $5.\n\n{EXHIBITS}\n"
README = "# Tracker\n\n[ACME](companies/acme.md), [template](ANALYSIS_TEMPLATE.md)\n"


@pytest.fixture
def exported(workspace: Workspace) -> Workspace:
    put(workspace.notion_ids, json.dumps(ADDRESSES))
    put(workspace.readme, README)
    put(workspace.page("acme"), PAGE)
    return workspace


def test_a_pages_links_become_web_addresses() -> None:
    text = company_text(PAGE, PAGES, "acme.md")
    assert text.startswith(r"Competes with [Euro Co](https://app.notion.com/p/bb22) for \$5.")
    assert "[exhibit guide](https://app.notion.com/p/dd44)" in text


def test_a_retired_pages_links_are_found_one_folder_deeper() -> None:
    shelved = PAGE.replace("](../", "](../../").replace("](euro-co.md)", "](../euro-co.md)")
    assert company_text(shelved, PAGES, "acme.md") == company_text(PAGE, PAGES, "acme.md")


def test_a_page_without_its_exhibits_note_is_refused() -> None:
    with pytest.raises(ValueError, match=r"acme\.md: 0 exhibit notes"):
        company_text("# ACME\n\nText.\n", PAGES, "acme.md")


def test_a_local_link_left_over_is_refused() -> None:
    with pytest.raises(ValueError, match="a local link is left"):
        guide_text("[Widget](companies/widget-ag.md)", PAGES)


def test_an_export_names_the_pages_changed_since_the_last_push(
    exported: Workspace, tmp_path: Path
) -> None:
    export(exported, tmp_path / "first", None)
    put(exported.page("acme"), PAGE.replace("$5", "$6"))
    assert export(exported, tmp_path / "second", tmp_path / "first" / "manifest.json") == ["acme"]
    assert r"\$6" in (tmp_path / "second" / "acme.md").read_text()


def test_the_guide_is_exported_with_the_pages(exported: Workspace, tmp_path: Path) -> None:
    export(exported, tmp_path / "out", None)
    assert (tmp_path / "out" / "guide.md").read_text() == (
        "[ACME](https://app.notion.com/p/aa11), [template](https://app.notion.com/p/cc33)\n"
    )


def test_a_page_without_an_address_stops_the_export(exported: Workspace, tmp_path: Path) -> None:
    put(exported.page("widget-ag"), PAGE)
    with pytest.raises(ValueError, match="for widget-ag"):
        export(exported, tmp_path / "out", None)
