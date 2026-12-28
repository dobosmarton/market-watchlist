"""Turn the company pages into Notion-ready markdown, one file per page, for the pushing agent.

``manifest.json`` beside the files gives each one's name (a slug, or ``guide`` for the workspace's
README) and the sha256 of its text; compared with the last push's, it says which pages to push.
The Notion pages' addresses are the owner's own, in ``notion_manifest.json`` of the workspace.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from wl.rounds.manifests import changed_since, digest, write_manifest
from wl.rounds.workspace import RETIRED

if TYPE_CHECKING:
    from pathlib import Path

    from wl.rounds.workspace import Workspace

ADDRESS = "https://app.notion.com/p/"
GUIDE = "guide"

TITLE = re.compile(r"\A# [^\n]+\n\n")  # a Notion page has its title outside its text
EXHIBITS_NOTE = re.compile(
    r"Store chart images, source data and other exhibits in \[`assets/[^`]+/`\]"
    r"\(\.\./assets/[^)]+/\)\. See the \[exhibit guide\]\(\.\./assets/README\.md\) for naming and "
    r"source notes\."
)
DOLLAR = re.compile(r"(?<!\\)\$")  # Notion reads a bare one as the start of a formula
ARCHIVED_PAGE = re.compile(r"\[([^\]]+)\]\(_archive/([\w-]+\.md)\)")
ARCHIVE_FOLDER = "[`companies/_archive/`](companies/_archive/)"
ARCHIVED_IN_GUIDE = re.compile(r"\[`companies/_archive/`\]\(companies/_archive/([\w-]+\.md)\)")
# a link to a local file, which would be dead in Notion
LOCAL_LINK = re.compile(r"\]\((?:\.\.?/|companies/|assets/|ANALYSIS|[\w-]+\.md\))")


class PageId(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str

    @property
    def url(self) -> str:
        return f"{ADDRESS}{self.id.replace('-', '')}"


class NotionPages(BaseModel):
    """The owner's Notion pages: one per company file, the page template and the exhibit guide."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    companies: dict[str, PageId]  # by the page's file name, acme.md
    template: PageId
    exhibits: PageId


def export(workspace: Workspace, out: Path, since: Path | None) -> list[str]:
    """Write every page and the manifest; name those that changed since a push, or list all."""
    pages = NotionPages.model_validate_json(workspace.notion_ids.read_bytes())
    texts = {
        name.removesuffix(".md"): company_text(path.read_text(encoding="utf-8"), pages, name)
        for name in pages.companies
        if (path := _page(workspace, name)) is not None
    }
    texts[GUIDE] = guide_text(workspace.readme.read_text(encoding="utf-8"), pages)
    if missing := _without_address(workspace, pages):
        msg = f"no Notion page in {workspace.notion_ids} for {', '.join(missing)}"
        raise ValueError(msg)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (out / f"{name}.md").write_text(text, encoding="utf-8")
    manifest = {name: digest(text.encode()) for name, text in texts.items()}
    write_manifest(out, manifest)
    if since is None:
        return [f"{name}.md {len(text)}" for name, text in sorted(texts.items())]
    return changed_since(manifest, since)


def _page(workspace: Workspace, name: str) -> Path | None:
    """Return a company's page, in retired/ once it left the watchlist; None without one."""
    slug = name.removesuffix(".md")
    places = (workspace.page(slug), workspace.page(slug, retired=True))
    return next((path for path in places if path.is_file()), None)


def _without_address(workspace: Workspace, pages: NotionPages) -> list[str]:
    return sorted(
        path.stem for path in workspace.companies.glob("*.md") if path.name not in pages.companies
    )


def company_text(text: str, pages: NotionPages, name: str) -> str:
    """Return a company page as Notion takes it: every local link turned into a web address."""
    slug = name.removesuffix(".md")
    text = TITLE.sub("", text.replace("](../../", "](../"))  # a retired page is one folder deeper
    text, found = EXHIBITS_NOTE.subn(
        "Add chart images, data tables and hosted interactive chart embeds below. "
        f"Keep any underlying local source files in `assets/{slug}/`. "
        f"See the [exhibit guide]({pages.exhibits.url}) for source and caption notes.",
        text,
    )
    if found != 1:
        msg = f"{name}: {found} exhibit notes, not one"
        raise ValueError(msg)
    for other, page in pages.companies.items():
        for link in (other, f"{RETIRED}/{other}", f"../{other}"):
            text = text.replace(f"]({link})", f"]({page.url})")
    # a returning company's page names its old one, which has no page in Notion
    text = ARCHIVED_PAGE.sub(r"\1 (local file `companies/_archive/\2`)", text)
    return _finished(text, pages, name)


def guide_text(text: str, pages: NotionPages) -> str:
    text = TITLE.sub("", text)
    for name, page in pages.companies.items():
        for link in (f"companies/{name}", f"companies/{RETIRED}/{name}"):
            text = text.replace(f"({link})", f"({page.url})")
    text = text.replace(ARCHIVE_FOLDER, "`companies/_archive/` (local folder)")
    text = ARCHIVED_IN_GUIDE.sub(r"`companies/_archive/\1` (local file)", text)
    return _finished(text, pages, GUIDE)


def _finished(text: str, pages: NotionPages, name: str) -> str:
    """Point the links to the shared guides at their pages, and refuse a local link left over."""
    for folder in ("../", ""):
        text = text.replace(f"({folder}ANALYSIS_TEMPLATE.md)", f"({pages.template.url})")
        text = text.replace(f"({folder}assets/README.md)", f"({pages.exhibits.url})")
    if left := LOCAL_LINK.search(text):
        msg = f"{name}: a local link is left: {text[left.start() : left.end() + 40]!r}"
        raise ValueError(msg)
    return DOLLAR.sub(r"\\$", text)
