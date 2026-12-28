"""Publishing: a whole publish on a made-up dashboard, and what stops one."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from wl.rounds.dashboard import publish
from wl.rounds.dashboard.publish import Places, StopError
from wl.rounds.workspace import Round

from .conftest import ROUND, put

NOW = datetime(2030, 3, 15, 18, 30, tzinfo=UTC)
DATA_VERSION = 4
PAGE_VERSION = 7

type Documents = dict[str, tuple[int, dict[str, object]]]  # by name: the version and the content


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Dashboard:
    """The artifact's store as Claude's tools see it, and the files on this side."""

    root: Path
    page: dict[str, str] = field(default_factory=dict)
    live_data: Documents = field(default_factory=dict)
    live_page: Documents = field(default_factory=dict)
    uploads: list[dict[str, str]] = field(default_factory=list)

    @property
    def round(self) -> Round:
        return Round(self.root / "round", ROUND)

    @property
    def places(self) -> Places:
        page = {name: text.encode() for name, text in self.page.items()}
        return Places(page, self.root / "published.json")

    def build(self, **files: str) -> None:
        for name, text in files.items():
            put(self.round.dash / f"{name}.json", text)
        manifest = {name: sha(text) for name, text in files.items()}
        put(self.round.dash / "manifest.json", json.dumps(manifest))

    def upload(self, path: Path) -> str:
        opaque_id = f"{len(self.uploads) + 1:032x}"
        self.uploads.append({"opaque_id": opaque_id, "sha256": sha(path.read_text())})
        return f"/_blob/{opaque_id}"

    def lists(self) -> tuple[Path, Path]:
        """Save the two collections as `db_list` does, one document per line."""
        return self._list("datasets", self.live_data), self._list("files", self.live_page)

    def _list(self, name: str, documents: Documents) -> Path:
        lines = [
            json.dumps({"notice": "n", "data": data, "id": key, "version": version})
            for key, (version, data) in documents.items()
        ]
        return put(self.root / f"{name}.txt", "\n".join(lines) + "\n")

    def answers(self) -> list[Path]:
        """Save the upload answers as a transcript holds them: JSON inside a JSON string."""
        line = json.dumps({"content": json.dumps({"assets": self.uploads})})
        return [put(self.root / "transcript.jsonl", line + "\n")]

    def prepare(self) -> list[str]:
        return publish.prepare(self.places, self.round, *self.lists())

    def writes(self) -> list[str]:
        return publish.writes(self.places, self.round, self.answers(), NOW)

    def verify(self) -> list[str]:
        return publish.verify(self.places, self.round, *self.lists())

    def send(self, printed: list[str]) -> None:
        """Carry out the printed db_write_files call as the store would."""
        for write in json.loads(printed[-1].removeprefix("db_write_files files: ")):
            collection, name = write["path"].split("/")
            documents = {"datasets": self.live_data, "files": self.live_page}[collection]
            version, old = documents.get(name, (0, {}))
            assert write.get("ifVersion", 0) == version
            new = json.loads(Path(write["file_path"]).read_text())
            documents[name] = (version + 1, new if write["op"] == "set" else {**old, **new})


@pytest.fixture
def board(tmp_path: Path) -> Dashboard:
    """Return a dashboard published once and recorded: two data files and two page files."""
    board = Dashboard(tmp_path, page={"index.html": "<p>Widgets</p>", "common.js": "// widgets"})
    board.build(prices="[1]", scores="[50]")
    for name in ("prices", "scores"):
        url = board.upload(board.round.dash / f"{name}.json")
        board.live_data[name] = (DATA_VERSION, {"title": name, "source": {"url": url}})
    for name, text in board.page.items():
        board.live_page[name] = (PAGE_VERSION, {"text": text})
    publish.adopt(board.places, *board.lists(), board.answers())
    return board


def test_a_publish_sends_only_what_changed_and_is_recorded(board: Dashboard) -> None:
    board.build(prices="[2]", scores="[50]")
    board.page["common.js"] = "// better widgets é"

    planned = board.prepare()
    assert planned[0] == "to publish: 1 data files, 1 page files"
    [upload] = json.loads(planned[-1].removeprefix("upload_asset files: "))
    assert upload["name"] == "prices.json"
    url = board.upload(Path(upload["path"]))

    board.send(board.writes())
    assert board.live_data["prices"][1]["title"] == "prices"
    assert board.live_data["scores"][0] == DATA_VERSION

    board.verify()
    state = json.loads(board.places.state.read_text())
    assert state["data"]["prices"] == {"sha256": sha("[2]"), "url": url}
    assert state["page"]["common.js"] == sha("// better widgets é")
    assert not board.round.publish.exists()
    assert board.prepare() == ["nothing to publish"]


@pytest.mark.parametrize("collection", ["page", "data"])
def test_an_edit_made_online_stops_the_publish(board: Dashboard, collection: str) -> None:
    if collection == "page":
        board.live_page["index.html"] = (PAGE_VERSION + 1, {"text": "<p>Edited online</p>"})
    else:
        board.live_data["prices"] = (DATA_VERSION + 1, {"source": {"url": "/_blob/other"}})
    board.build(prices="[2]", scores="[50]")
    with pytest.raises(StopError, match="could overwrite an edit"):
        board.prepare()
    assert not board.round.publish.exists()


def test_data_that_does_not_match_its_manifest_stops_the_publish(board: Dashboard) -> None:
    put(board.round.dash / "prices.json", "[3]")
    with pytest.raises(StopError, match="build again: prices"):
        board.prepare()


def test_a_missing_upload_stops_the_writes(board: Dashboard) -> None:
    board.build(prices="[2]", scores="[50]")
    board.prepare()
    with pytest.raises(StopError, match="no upload found for prices"):
        board.writes()


def test_a_page_edited_after_prepare_stops_the_writes(board: Dashboard) -> None:
    board.page["common.js"] = "// one"
    board.prepare()
    board.page["common.js"] = "// two"
    with pytest.raises(StopError, match="changed since `prepare`"):
        board.writes()


def test_verify_names_what_did_not_arrive_and_records_nothing(board: Dashboard) -> None:
    board.page["common.js"] = "// one"
    board.prepare()
    board.writes()
    before = board.places.state.read_text()
    with pytest.raises(StopError, match=r"differs from what was sent: files/common\.js"):
        board.verify()
    assert board.places.state.read_text() == before
    assert (board.round.publish / "plan.json").exists()


def test_a_new_data_file_takes_its_title_from_the_build(board: Dashboard) -> None:
    board.build(prices="[1]", scores="[50]", peers="[7]")
    board.prepare()
    board.upload(board.round.dash / "peers.json")
    board.send(board.writes())
    version, document = board.live_data["peers"]
    assert (version, document["title"]) == (1, "Peers")
    assert document["updated"] == {"at": "2030-03-15T18:30:00Z", "by": "Claude"}


def test_a_page_file_too_large_for_the_store_stops_the_writes(board: Dashboard) -> None:
    board.page["common.js"] = "x" * (publish.DOCUMENT_BYTES + 1)
    board.prepare()
    with pytest.raises(StopError, match=r"split it: common\.js"):
        board.writes()


def test_a_publish_before_the_first_adopt_is_refused(board: Dashboard) -> None:
    board.places.state.unlink()
    with pytest.raises(StopError, match="run `adopt` first"):
        board.prepare()


def test_adopt_names_a_local_page_that_differs(board: Dashboard) -> None:
    board.page["common.js"] = "// not published"
    lines = publish.adopt(board.places, *board.lists(), board.answers())
    assert lines[-1] == "the local page differs from the dashboard: common.js"


def test_uploads_are_split_into_calls_within_the_limit(tmp_path: Path) -> None:
    paths = [put(tmp_path / f"{n}.json", "[]") for n in range(publish.UPLOAD_FILES + 1)]
    assert [len(call) for call in publish.upload_calls(paths)] == [publish.UPLOAD_FILES, 1]
