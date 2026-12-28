"""Publish a round's dashboard the same way every time: prepare, writes, verify.

The dashboard lives in an artifact's store, which only Claude's tools can write, so this module
does everything around those calls: what to send, whether it is safe to send, and whether it
arrived. "Lists" are the files `db_list` saves (`as_file`) for the store's `datasets` and `files`
collections.

- ``prepare`` stops when the built data does not match its manifest, or when the dashboard holds
  something this module did not publish (an edit made online, which publishing would overwrite).
  Otherwise it writes ``publish/plan.json`` into the round's folder and gives the files to
  upload, one `upload_asset` call per line.
- ``writes`` finds each uploaded file's address by its sha256 in the saved upload answers (the
  session's transcript will do), writes one document per change into ``publish/`` and gives the
  `files` of the single `db_write_files` call that sends them all.
- ``verify``, on fresh lists, compares the dashboard with the plan. When all of it matches it
  records what is published in the workspace's ``published.json`` and removes the documents;
  otherwise it names what differs and records nothing.
- ``adopt`` records what the dashboard holds now, for a first run or after an online edit was
  copied into the page. It publishes nothing.

Nothing here talks to the network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, TypeAdapter

from wl.rounds.dashboard.build import DATASETS as BUILT
from wl.rounds.dashboard.page import page_files
from wl.rounds.manifests import MANIFEST, digest, read_manifest

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence
    from datetime import datetime
    from pathlib import Path

    from wl.rounds.workspace import Round, Workspace

PLAN_NAME = "plan.json"
DATASETS = "datasets"
FILES = "files"
AUTHOR = "Claude"

KIB = 1024
UPLOAD_FILES = 25  # an upload_asset call's limits
UPLOAD_BYTES = 64 * KIB * KIB
WRITE_FILES = 50  # a db_write_files call's limits
WRITE_BYTES = 960 * KIB
DOCUMENT_BYTES = 256 * KIB

# an uploaded file's id and sha256 in an answer, whose quotes a transcript escapes
UPLOADED = re.compile(
    r'opaque_id\\*"\s*:\s*\\*"([0-9a-f]{32})\\*"[^{}]*?\\*"sha256\\*"\s*:\s*\\*"([0-9a-f]{64})\\*"'
)


class StopError(ValueError):
    """A reason not to go on, for the person who publishes."""


class Saved(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class Source(Saved):
    url: str


class Content(Saved):
    """The parts of a stored document this script reads: a data file's address or a page's text."""

    source: Source | None = None
    text: str | None = None


class Document(Saved):
    id: str
    version: int
    data: Content | None = None  # left out of a list when it is too large


class PublishedData(Saved):
    sha256: str
    url: str


class Published(Saved):
    """What the dashboard held after the last verified publish."""

    data: dict[str, PublishedData]
    page: dict[str, str]  # each page file's sha256


class Change(Saved):
    name: str
    sha256: str
    version: int | None  # the document's version to replace; None for a new one


class Plan(Saved):
    data: tuple[Change, ...]
    page: tuple[Change, ...]


JSON = TypeAdapter[object](object)


@dataclass(frozen=True, slots=True)
class Places:
    """The page as it would be published, and where the plan and the record of it are."""

    page: Mapping[str, bytes]  # each page file's content
    state: Path

    @classmethod
    def of(cls, workspace: Workspace) -> Self:
        page = page_files(workspace.settings.dashboard_dir, workspace.glossary)
        return cls(page, workspace.published)


def to_json(value: object) -> str:
    return JSON.dump_json(value).decode()


def read_list(path: Path) -> dict[str, Document]:
    """Read a collection as `db_list` saved it, one document per line, by id."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        msg = f"{path} lists nothing"
        raise StopError(msg)
    return {found.id: found for found in map(Document.model_validate_json, lines)}


def addresses(documents: Mapping[str, Document]) -> dict[str, str]:
    """Return each data file's address in the dashboard."""
    found = {name: d.data.source.url for name, d in documents.items() if d.data and d.data.source}
    _all_read(documents, found, "address")
    return found


def page_digests(documents: Mapping[str, Document]) -> dict[str, str]:
    """Return the sha256 of each page file's text in the dashboard."""
    found = {
        name: digest(d.data.text.encode())
        for name, d in documents.items() if d.data and d.data.text is not None
    }  # fmt: skip
    _all_read(documents, found, "text")
    return found


def _all_read(documents: Mapping[str, Document], found: Mapping[str, str], what: str) -> None:
    if missing := sorted(set(documents) - set(found)):
        msg = f"no {what} in the list for {', '.join(missing)}: is it the right collection?"
        raise StopError(msg)


def read_state(places: Places) -> Published:
    if not places.state.is_file():
        msg = f"{places.state} is missing: run `adopt` first"
        raise StopError(msg)
    return Published.model_validate_json(places.state.read_bytes())


def read_plan(round_: Round) -> Plan:
    path = round_.publish / PLAN_NAME
    if not path.is_file():
        msg = f"{path} is missing: run `prepare` first"
        raise StopError(msg)
    return Plan.model_validate_json(path.read_bytes())


def page_state(places: Places) -> dict[str, str]:
    """Return the sha256 of each page file as it would be published."""
    return {name: digest(content) for name, content in places.page.items()}


def built_data(round_: Round) -> dict[str, str]:
    """Return the manifest of the round's data files, once each file is known to match it."""
    path = round_.dash / MANIFEST
    if not path.is_file():
        msg = f"{path} is missing: build the data first (`wl round check {round_.day}`)"
        raise StopError(msg)
    manifest = read_manifest(path)
    wrong = [
        name for name, sha256 in manifest.items() if _digest_of(_data_file(round_, name)) != sha256
    ]
    if wrong:
        msg = f"changed or missing since the build, so build again: {', '.join(wrong)}"
        raise StopError(msg)
    return manifest


def _data_file(round_: Round, name: str) -> Path:
    return round_.dash / f"{name}.json"


def _document(round_: Round, collection: str, name: str) -> Path:
    return round_.publish / f"{collection}-{name.removesuffix('.json')}.json"


def _digest_of(path: Path) -> str | None:
    return digest(path.read_bytes()) if path.is_file() else None


def changes(
    wanted: Mapping[str, str], published: Mapping[str, str], live: Mapping[str, Document]
) -> tuple[Change, ...]:
    """Return what to send: each file that is not in the dashboard as wanted."""
    return tuple(
        Change(name=name, sha256=sha256, version=live[name].version if name in live else None)
        for name, sha256 in wanted.items()
        if name not in live or published.get(name) != sha256
    )


def edited_online(state: Published, urls: Mapping[str, str], page: Mapping[str, str]) -> list[str]:
    """Return what the dashboard holds that differs from the last verified publish."""
    known = {name: data.url for name, data in state.data.items()}
    return [f"{DATASETS}/{name}" for name in sorted(_differing(known, urls))] + [
        f"{FILES}/{name}" for name in sorted(_differing(state.page, page))
    ]


def _differing(known: Mapping[str, str], live: Mapping[str, str]) -> set[str]:
    return {name for name in known.keys() | live.keys() if known.get(name) != live.get(name)}


def upload_calls(paths: Sequence[Path]) -> list[list[dict[str, str]]]:
    """Split the files into `upload_asset` calls within its limits."""
    calls: list[list[dict[str, str]]] = []
    size = 0
    for path in paths:
        added = path.stat().st_size
        if not calls or len(calls[-1]) == UPLOAD_FILES or size + added > UPLOAD_BYTES:
            calls.append([])
            size = 0
        calls[-1].append({"name": path.name, "path": str(path)})
        size += added
    return calls


def prepare(places: Places, round_: Round, datasets: Path, files: Path) -> list[str]:
    """Plan the publish and return the lines to print."""
    state = read_state(places)
    live_data, live_page = read_list(datasets), read_list(files)
    if edited := edited_online(state, addresses(live_data), page_digests(live_page)):
        msg = (
            f"not as last published, so publishing could overwrite an edit: {', '.join(edited)}. "
            "Copy the edit into the page or decide to drop it, then run `adopt`"
        )
        raise StopError(msg)
    manifest, page = built_data(round_), page_state(places)
    known = {name: data.sha256 for name, data in state.data.items()}
    plan = Plan(data=changes(manifest, known, live_data), page=changes(page, state.page, live_page))
    left = [f"{DATASETS}/{name}" for name in sorted(live_data.keys() - manifest.keys())]
    left += [f"{FILES}/{name}" for name in sorted(live_page.keys() - page.keys())]
    lines = [f"left in the dashboard, no longer built: {', '.join(left)}"] if left else []
    if not plan.data and not plan.page:
        return [*lines, "nothing to publish"]
    round_.publish.mkdir(exist_ok=True)
    plan_file = round_.publish / PLAN_NAME
    plan_file.write_text(plan.model_dump_json(indent=2) + "\n", encoding="utf-8")
    lines.append(f"to publish: {len(plan.data)} data files, {len(plan.page)} page files")
    if plan.page:
        lines.append(f"page files: {', '.join(change.name for change in plan.page)}")
    calls = upload_calls([_data_file(round_, change.name) for change in plan.data])
    return [*lines, *(f"upload_asset files: {to_json(call)}" for call in calls)]


def uploaded(answers: Iterable[Path], wanted: set[str]) -> dict[str, str]:
    """Return the address of each wanted sha256 found in the upload answers, the latest one."""
    return {sha256: url for url, sha256 in _uploads(answers) if sha256 in wanted}


def _uploads(answers: Iterable[Path]) -> Iterator[tuple[str, str]]:
    """Give the address and the sha256 of every upload the answers name."""
    for path in answers:
        text = path.read_text(encoding="utf-8", errors="replace")
        for found in UPLOADED.finditer(text):
            yield f"/_blob/{found[1]}", found[2]


def data_document(change: Change, url: str, now: datetime) -> dict[str, object]:
    """Point a data file's document at its upload; a new one gets its title and inputs too."""
    source = {"format": "json", "kind": "file", "name": f"{change.name}.json", "url": url}
    updated = {"at": f"{now:%Y-%m-%dT%H:%M:%SZ}", "by": AUTHOR}
    if change.version is not None:
        return {"source": source, "updated": updated}
    built = BUILT[change.name]
    described = {"title": built.title, "description": built.inputs, "fixed": True}
    return {**described, "source": source, "updated": updated}


def page_document(places: Places, change: Change) -> dict[str, object]:
    content = places.page.get(change.name, b"")
    if digest(content) != change.sha256:
        msg = f"{change.name} changed since `prepare`: run it again"
        raise StopError(msg)
    return {"text": content.decode()}


def writes(places: Places, round_: Round, answers: Sequence[Path], now: datetime) -> list[str]:
    """Write the documents to send and return the lines to print."""
    plan = read_plan(round_)
    urls = uploaded(answers, {change.sha256 for change in plan.data})
    if missing := [change.name for change in plan.data if change.sha256 not in urls]:
        msg = f"no upload found for {', '.join(missing)}: upload them, then run this again"
        raise StopError(msg)
    documents = [
        (DATASETS, change, data_document(change, urls[change.sha256], now)) for change in plan.data
    ] + [(FILES, change, page_document(places, change)) for change in plan.page]
    texts = [to_json(document) for _, _, document in documents]
    _within_limits([change.name for _, change, _ in documents], texts)
    calls: list[dict[str, object]] = []
    for (collection, change, _), text in zip(documents, texts, strict=True):
        path = _document(round_, collection, change.name)
        path.write_text(text, encoding="utf-8")
        whole = collection == FILES or change.version is None
        version = {} if change.version is None else {"ifVersion": change.version}
        calls.append({
            "op": "set" if whole else "update", "path": f"{collection}/{change.name}",
            "file_path": str(path), **version,
        })  # fmt: skip
    return [f"db_write_files files: {to_json(calls)}"]


def _within_limits(names: Sequence[str], texts: Sequence[str]) -> None:
    """Stop when one call cannot carry the publish: in two, the page could be half new."""
    sizes = [len(text.encode()) for text in texts]
    if large := [name for name, size in zip(names, sizes, strict=True) if size > DOCUMENT_BYTES]:
        msg = f"over {DOCUMENT_BYTES // KIB} KiB, so split it: {', '.join(large)}"
        raise StopError(msg)
    if len(texts) > WRITE_FILES or sum(sizes) > WRITE_BYTES:
        msg = (
            f"{len(texts)} documents of {sum(sizes) // KIB} KiB do not fit in one call "
            f"({WRITE_FILES} documents, {WRITE_BYTES // KIB} KiB)"
        )
        raise StopError(msg)


def sent_address(round_: Round, change: Change) -> str:
    """Return the address `writes` put in a data file's document."""
    path = _document(round_, DATASETS, change.name)
    sent = Content.model_validate_json(path.read_bytes()) if path.is_file() else Content()
    if sent.source is None:
        msg = f"no document for {change.name}: run `writes` first"
        raise StopError(msg)
    return sent.source.url


def verify(places: Places, round_: Round, datasets: Path, files: Path) -> list[str]:
    """Record the publish once the dashboard holds exactly it; return the lines to print."""
    plan, state = read_plan(round_), read_state(places)
    sent = {
        change.name: PublishedData(sha256=change.sha256, url=sent_address(round_, change))
        for change in plan.data
    }
    expected = Published(
        data=dict(sorted((state.data | sent).items())),
        page=dict(sorted((state.page | {c.name: c.sha256 for c in plan.page}).items())),
    )
    live_urls, live_page = addresses(read_list(datasets)), page_digests(read_list(files))
    if differs := edited_online(expected, live_urls, live_page):
        msg = f"the dashboard differs from what was sent: {', '.join(differs)}"
        raise StopError(msg)
    write_state(places, expected)
    for collection, sent_changes in ((DATASETS, plan.data), (FILES, plan.page)):
        for change in sent_changes:
            _document(round_, collection, change.name).unlink(missing_ok=True)
    (round_.publish / PLAN_NAME).unlink()
    if not any(round_.publish.iterdir()):
        round_.publish.rmdir()
    sent_counts = f"{len(plan.data)} data files, {len(plan.page)} page files"
    held = f"the dashboard holds {len(expected.data)} and {len(expected.page)}"
    return [f"published and verified: {sent_counts}; {held}"]


def write_state(places: Places, state: Published) -> None:
    places.state.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")


def adopt(places: Places, datasets: Path, files: Path, answers: Sequence[Path]) -> list[str]:
    """Record what the dashboard holds now; return the lines to print."""
    urls, page = addresses(read_list(datasets)), page_digests(read_list(files))
    found = dict(_uploads(answers))
    if unknown := sorted(name for name, url in urls.items() if url not in found):
        msg = f"the answers do not name the upload of {', '.join(unknown)}"
        raise StopError(msg)
    data = {name: PublishedData(sha256=found[url], url=url) for name, url in sorted(urls.items())}
    write_state(places, Published(data=data, page=dict(sorted(page.items()))))
    lines = [f"recorded {len(data)} data files and {len(page)} page files in {places.state}"]
    if different := sorted(_differing(page_state(places), page)):
        lines.append(f"the local page differs from the dashboard: {', '.join(different)}")
    return lines
