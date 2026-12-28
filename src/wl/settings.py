"""Runtime settings, read from environment variables (prefix ``WL_``) and ``.env``."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from collections.abc import Callable


def _private(name: str) -> Callable[[dict[str, object]], Path]:
    """Place a file or folder in `private_dir`, for when its own setting names no other place."""

    def place(validated: dict[str, object]) -> Path:
        return Path(str(validated["private_dir"])) / name

    return place


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WL_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    export_dir: Path = Path("exports")

    # the owner's own files, which this public repo ignores: all in one folder, so that they can
    # live in a private repo of their own (the fields below are placed in it)
    private_dir: Path = Path()
    watchlist_path: Path = Field(default_factory=_private("watchlist.yaml"))
    trades_path: Path = Field(default_factory=_private("trades.yaml"))  # our own share trades
    # the owner's controls over the selection
    selection_path: Path = Field(default_factory=_private("selection.yaml"))
    manual_dir: Path = Field(default_factory=_private("financials"))
    research_dir: Path = Field(default_factory=_private("research"))  # our notes per company
    industries_dir: Path = Field(default_factory=_private("industries"))
    # companies looked at for a place on the list
    candidates_dir: Path = Field(default_factory=_private("candidates"))

    workspace_dir: Path = Path("..")  # the company pages and research rounds (see wl.rounds)
    dashboard_dir: Path = Path("ui/dashboard")  # the page `wl round dashboard` publishes
    storage: Literal["duckdb", "ducklake"] = "duckdb"

    sec_user_agent: str = Field(
        default="market-watchlist contact@example.com",
        description="SEC fair-access policy: identify the client with a name and email.",
    )
    twelvedata_api_key: SecretStr | None = None

    http_timeout_s: float = 30.0
    price_history_days: int = 400
    valuation_history_years: int = 10  # monthly closes and FX rates behind the multiples' history
    benchmark_refresh_days: int = 30  # the aggregated industry averages change once a year
    # averages older than this after a fetch: the new year's file did not come, so say so
    benchmark_max_age_days: int = 400
    # what the track record measures a verdict against, beside its peers: a world equity
    # index fund in EUR that reinvests its dividends (iShares Core MSCI World, Amsterdam)
    benchmark_index: str = "IWDA.AS"
    filings_history_days: int = 365  # SEC filings and insider trades

    @property
    def db_path(self) -> Path:
        return self.data_dir / "watchlist.duckdb"
