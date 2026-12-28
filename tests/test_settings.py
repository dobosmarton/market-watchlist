"""Where the owner's private files are looked for."""

from pathlib import Path

import pytest

from wl.settings import Settings

PLACES = {
    "watchlist_path": "watchlist.yaml",
    "trades_path": "trades.yaml",
    "selection_path": "selection.yaml",
    "manual_dir": "financials",
    "research_dir": "research",
    "industries_dir": "industries",
    "candidates_dir": "candidates",
}


@pytest.fixture(autouse=True)
def _no_owner_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Leave out the settings of whoever runs the tests: their .env and their environment."""
    monkeypatch.chdir(tmp_path)
    for name in ("private_dir", *PLACES):
        monkeypatch.delenv(f"WL_{name.upper()}", raising=False)


def places(settings: Settings) -> dict[str, Path]:
    return {name: Path(str(getattr(settings, name))) for name in PLACES}


def test_the_private_files_are_beside_the_code_by_default() -> None:
    assert places(Settings()) == {name: Path(place) for name, place in PLACES.items()}


def test_one_setting_moves_all_the_private_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WL_PRIVATE_DIR", "../mine")
    assert places(Settings()) == {name: Path("../mine") / place for name, place in PLACES.items()}


def test_a_files_own_setting_wins_over_the_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WL_PRIVATE_DIR", "../mine")
    monkeypatch.setenv("WL_TRADES_PATH", "elsewhere/trades.yaml")
    settings = Settings()
    assert settings.trades_path == Path("elsewhere/trades.yaml")
    assert settings.watchlist_path == Path("../mine/watchlist.yaml")
