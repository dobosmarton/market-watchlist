# market-watchlist: notes for Claude

- Python 3.13, uv, src layout (`src/wl`). Run everything through `uv run` or `just`.
- Check a change as far as it needs, before you commit it. All must pass; ty is informational.
  - Only Markdown changed: nothing to run.
  - Anything else, for a pull request: `uv run ruff format --check .`, `uv run ruff check .`,
    `uv run basedpyright`, and the tests of what you changed, such as
    `uv run pytest -n 0 --no-cov tests/test_marts.py`. For `ui/`: `pnpm --dir ui check`.
    Leave the full suite to GitHub, which runs it for every pull request: it takes over 20
    minutes on a machine with two cores. Say in the pull request which tests you ran.
  - Anything else, straight to `main`: `just check`, the full suite with coverage ≥ 85%. pytest
    runs on one worker per core.
- Don't edit models while the scheduled jobs run: the 13:00 refresh until about 14:30, and the
  16:00 late pass (`wl refresh prices --stale`, `launchd/refresh.plist`) for a few minutes.
- Tests never touch the network: mock HTTP with respx and keep payloads in `tests/fixtures/`.
- Sources return typed records from `wl.models`; storage and SQL never see raw API payloads.
- Monetary values stay in the company's reporting currency in `raw_facts` and `fin_annual`
  (the trade's currency in `raw_insider_trades`); currency conversion happens only in the
  marts (`valuation.sql`, `insider_trades.sql`) using ECB rates.
- Marts are SQLMesh view models in `src/wl/transform/models/`; the raw tables they read are
  declared in `external_models.yaml` (a test checks it against `store.py`).
- MCP tools live in `src/wl/mcp_server.py` as plain functions over a `Store`; the server opens a
  read-only store per call. Only `refresh` and the list tools (`wl.live`) write.
- Chart views (MCP Apps) live in `ui/` (React, strict TypeScript, pnpm). `just ui` builds one
  self-contained page into `src/wl/ui/index.html` (gitignored); the server serves it for every
  view with `<html data-view>`. Each view in `ui/src/views/<view>/` parses the tool's existing
  result with a zod schema (keep it in step with the tool) and builds its Vega-Lite spec in a
  tested `spec.ts`; views never fetch data. `chart` data always comes from `run_query`. Tool
  results must stay usable as text. `pnpm check` in `ui/` must pass too (`just check` runs it).
- Signals: `marts.signals` has one row per event or standing condition, built from views such
  as `price_signals` and `fundamental_signals`; the `signals` tool reads it. A new signal
  source adds a `UNION ALL` branch there; thresholds live in its `limits` CTE. Filings and
  insider trades are generic records with a `source` column (sec, bafin, newsweb, nasdaq);
  `signal_sources.py` picks a company's source from its CIK, ISIN and listing, and the
  `filed` CTE in `signals.sql` classifies filings and exchange categories. Revenue and margin
  thresholds go by the kind of company (`bucket_limits`, keyed by `marts.profile`'s strategy).
  Trailing figures are compared with the twelve months a year before (`marts.year_on_year`,
  over the company's own interim figures in `marts.interim_facts`), with the latest fiscal
  year only where that cannot be had; a bank (`marts.profile`'s `bank`) gets no debt or cash
  flow signals.
- Calendar rows (`raw_calendar`) can be dated in the future, so the marts never compare with
  the current date; `signals_of` takes `today` and shows events up to `ahead` days on. A
  source's refresh replaces only its rows from today on (`replace_upcoming_calendar`). A date
  of our notes replaces Yahoo's only when it is confirmed; an estimate gives way to Yahoo's.
- Research notes (`research/<slug>.yaml`, gitignored; `research.example/acme.yaml` documents
  the format and a test loads it) are the owner's own view. The current view is derived in
  `marts.research`, never stored; keep the example and `sources/research.py` in step.
  A review moves the view only on grounds (`grounds:`): checks added before they were judged
  since the review before, a named event, or both; `view_grounds` says what the view rests on.
- When a check is answered is worked out once, in `marts.check_dates`: a check names the end of
  the period whose results answer it (`results_for`, dated by the calendar), a fixed day
  (`due`), or neither. Read its `date` there, never `raw_checks.due`.
- Trades (`trades.yaml`, gitignored; `trades.example.yaml` documents the format and a test
  loads it) are the owner's own buys and sells, read whole by `Job.TRADES`. Positions are
  derived in `marts.trades` and `marts.positions` (average cost, fees in; EUR at each trade
  day's rate), never stored. The file may state `capital_eur` (stored in `raw_capital` with
  the trades); a small bet's size limits are shares of it at cost, in `marts.size_limits`,
  and `marts.profile`'s `bet` says which companies are small bets. The file is written only by `wl.trades_file`, through
  `live.add_trades` (each trade at its place by date, all or none) and `live.remove_trade`.
  `signals` marks rows of held companies (`held`).
- A broker's records reach the project only as the generic records of `wl.reconcile`
  (instrument, trade, holding), passed in by Claude from the broker's own connector or an
  export; `reconcile` compares and changes nothing, and `add_trades` files what the owner
  agrees to. Nothing under `src/wl` names or calls a broker.
- Multiples over time (`marts.valuation_history`, `marts.own_valuation`) use annual figures
  for the past and for today alike, so today's value differs from `valuation` (TTM where
  10-Qs exist). Yahoo's monthly closes are on today's share basis; `marts.share_basis` brings
  older filed share counts onto it. `Job.HISTORY` replaces a company's closes and splits whole.
  A month's close is its last daily close (`month_ends`), never Yahoo's monthly bar, which
  can miss the month's last trading day for a day or two after the month ends.
- Trailing figures for companies without 10-Qs come from Yahoo's quarters
  (`raw_statement_figures`, `Job.STATEMENTS`), used per line only where Yahoo's figure for the
  latest fiscal year agrees with the filed one (`marts.interim_ttm`). A company's own interim
  figures (10-Qs, or `interim:` periods typed in `financials/<slug>.yaml`, form `interim`)
  always win and the two never mix for one company. Yahoo's figures never reach the decision
  score: `peer_valuation`'s fallback takes such a company's fiscal year.
- Analysts' estimates (`raw_estimates`, a snapshot per fetch day, and `raw_surprises`;
  `Job.ESTIMATES`) and US short interest (`raw_short_interest`, per settlement, with the
  day it was first read, which a later fetch keeps; `Job.SHORTS`)
  come from Yahoo and feed only `marts.signals` (through `marts.estimates`, `marts.surprises`
  and `marts.short_interest`) and the data brief, never the decision score. A revision is our
  own difference between two snapshots of one period: Yahoo's labels (`0q`, `0y` ...) roll at
  each period end, which a changed `year_ago` shows (for `+1y`, the `0y` row's).
- The decision score (`marts.score_parts`, `marts.scores`) only compares a company with its
  own history, its own figures (cash against its burn, `marts.funding`; its share count
  against earlier years, `marts.dilution`; its returns and debt on fixed thresholds,
  `marts.quality` and `marts.strength`; its last fiscal year against the one before,
  `marts.progress`), its own industry's peers or our readings of that industry; never add a
  part that compares it with the watchlist's other companies. Each company is scored on one
  ruleset (established, emerging, pre_revenue): its strategy in `marts.profile`, never chosen
  by slug; its industry file names its multiple and peers, not its ruleset. The weights of
  each live only in `marts.score_weights`. Emerging and pre-revenue companies are small
  bets (`marts.rulesets` says how each ruleset is held), whose `action` words (start small,
  add on proof, stop) live in `scores.sql`. The parts graded from filed figures (quality,
  strength, progress, dilution) are graded once, in `marts.measured_parts`, for today and
  for every fiscal year: `score_parts` reads today's rows, the backtest the rest. Their
  measures are worked out per fiscal year in the `*_history` marts, and `marts.quality`,
  `dilution` and `progress` are each history's latest row.
  Industry files (`industries/<key>.yaml`, gitignored; `industries.example/` is loaded by a
  test) keep the long-term trend and the hype reading apart. Every multiple of a listed share is worked out
  in `marts.listing_multiples` and nowhere else: over a source's raw trailing amounts
  (`raw_listing_figures`, which keeps no ready-made ratios) or over figures typed in from a
  peer's report. An industry never mixes the two bases (`marts.peer_multiples`).
- The score log (`score_log`, `score_part_log`, written by `run_refresh` after the marts
  build) is history: never rewrite past days and never delete it with a company. Outcomes,
  the track record, the backtest and the view record are derived in the marts. When what a part's points mean
  changes, raise `scale_version` in `score_parts.sql`. Each score is logged with its ruleset;
  rows logged before rulesets have none and count as established. The backtests use only
  what was known on each past day (an annual report from `marts.annual_reports`' date on)
  and today's thresholds: never tune a threshold to them.
- Every step of a refresh logs what it did to each score (`score_steps`, written by
  `wl.score_steps`; history like the score log), and `marts.verdict_changes` takes a crossing's
  cause from it. The scores are read before the rebuild, so on the old rules, and after it, on
  the new: every build of the marts goes through `pipeline.rebuild`, never `build_marts` alone,
  and a new `Job` needs its cause in `CAUSE_OF`.
- A verdict change that came from the company, its price or a cause not known (`review_wanted`)
  stands as `challenge_due` until a challenge of the new verdict in `challenges:` of the
  company's research file answers it; one of our data, our rules or its peers is an event
  (`verdict_moved`). Which challenge answers a verdict is decided once, in
  `marts.latest_verdict_changes`, for the signals, the `score` tool and the dashboard. A
  challenge never changes a score. The peers a median is taken over are `marts.peers_compared`,
  read by `peer_valuation` and `peer_sensitivity` alike.
- Where several reports give a figure, the newest filing's counts, whatever its tag; a concept's
  tag order only decides within one filing (`fin_annual_long`, `interim_facts`,
  `balance_sheet`). `corrections:` in `financials/<slug>.yaml` (form `correction`) are the only
  typed figures that beat filed ones, for lines a filing tags wrongly.
- Capex is the cash paid for property, plant and equipment, software and other intangibles,
  worked out once, in `marts.capital_spending`, from the lines of one report: its parts where
  it gives them, else its combined line or property alone, whichever is larger. Never add up
  lines of two reports. `fin_annual` and `interim_facts` read it.
- A split's effect on share counts is decided in `marts.share_splits` (is it in a report yet?),
  which `share_basis` and `fin_ttm` read; never compare split dates elsewhere.
- A company's cash, short-term investments and debt are worked out once, in
  `marts.balance_sheet` (annual report dates and interim period ends); `fin_annual` and
  `fin_ttm` read it, never their own formula. Net debt takes off cash and short-term
  investments, for our companies and for peers alike. What the notes say a loan comes to
  (concept `debt_notes`) counts only as a last resort.
- A market cap counts `fin_ttm.market_cap_shares`: the newest weighted basic shares (they hold
  pre-funded warrants), raised to a newer cover page's count when that is larger. Never the
  diluted count, whose convertible-note shares the EV already counts as debt. The cover count
  (`dei`, kind `cover`) is dated by its filing, so no year, quarter or balance sheet reads it.
  `marts.fin_gaps` flags a market cap more than 25% from the data source's (its `limits`).
- EBITDA adds back the write-downs inside operating profit (`fin_annual.write_downs`) and leaves
  out one-off gains typed under `adjustments:` (`one_off_gains`), as the peers' typed EBITDA
  does. Never map non-operating impairments (investments, equity-method stakes, credit
  losses, inventory) to the impairment concepts.
- A model names each mart once: one it needs twice is read in a first CTE of the same name
  (`fin_annual AS (SELECT * FROM marts.fin_annual)`). DuckDB plans a view again at every
  mention, with every view below it, so a second mention can cost seconds (a test checks it).
- SQLMesh rewrites `concat_ws` so that one NULL part empties the whole string; build such
  text with `CASE ... ELSE '' END` parts instead.
- `make_client` sends `sec_user_agent` (a name and email) to SEC hosts only; every other host
  gets `TOOL_USER_AGENT`, the tool's name without a contact address.
- `watchlist.yaml` is written only by `wl.watchlist_file`, which edits entry blocks as text and
  checks the result against the intended list; tests point `watchlist_path` at a tmp file.
- A company's data source is chosen in `watchlist.yaml`, never by branching on slugs in code.
  `financials/<slug>.yaml` also adds typed years to an `sec`/`esef` company (`WithManualYears`);
  they are stored even when that source fails (`write_without_source`).
- A company's strategy (established, emerging, pre_revenue) is `marts.strategies`' screen of its
  own figures, unless the owner set `strategy:` in its watchlist entry; never chosen by slug.
  The screen's thresholds live in its `limits` CTE. `marts.profile` is that plus the cash burn;
  a mart that needs only the strategy, `bet` or `bank` reads `marts.strategies`, which plans faster.
- Trials: `trials_sponsor` in a watchlist entry is the registry's own lead sponsor name, and
  `Job.TRIALS` keeps only the studies led by exactly that name (ignoring case). Each version
  the registry posts is a row of `raw_trials`, inserted once (`INSERT OR IGNORE`); a change is
  a version against the one before (`marts.trials`), never an overwrite. Running trials'
  estimated primary completions are `raw_calendar` rows of source `clinicaltrials`, written
  with `replace_upcoming_calendar`. Nothing from the registry reaches the decision score.
- Sector series: `series:` in an industry file names Yahoo symbols (`raw_industry_series`);
  `Job.SERIES` keeps their daily closes in `raw_series_closes`, never in `raw_market_closes`
  (month-ends that feed the track record). `marts.series_moves` and the `series_move` signal
  read them; the decision score never does.
- Selection (`marts.candidate_screen`, `watchlist_standing`, `selection`; `wl.selection`) sits
  above the decision score: it reads scores, reviews and checks, and no score part ever reads
  it. Its thresholds live in those models' `limits` CTEs, each in one of them only; its size
  limits, `pinned`, `blocked` and `enabled` are the owner's `selection.yaml`. A held company never leaves by it, and a low score alone is never a rule.
  Only `wl select --apply` carries a plan out, through `wl.live`, adds before retirements.
- `buyable: false` in a watchlist entry marks a company the owner's broker does not offer yet.
  It changes no score and no verdict, only the action's words; the selection gives such
  companies places of their own (`outside`), which never count towards the size or displace.
  Only `live.set_buyable` changes it, and the code names no broker.
- Retiring (`live.retire_company`) is not removing: the company moves to `retired:` in
  `watchlist.yaml` and out of `companies`, so every mart of today drops it, while its score
  log, notes, month-end closes and industry membership stay for the track record (not for
  the backtests, which only try today's companies). Jobs skip
  it unless `CompanyJob.with_retired`. Every change to the list is a row of `selection_log`;
  the owner's own have the rule `owner`, which the round's limits never count.
- Research rounds (`wl.rounds`, the `wl round` commands) work on the owner's private workspace
  (`WL_WORKSPACE_DIR`: company pages, event notes, round folders), which is no part of this repo.
  To run a round, follow `docs/research-round/README.md`; `briefs/` there holds what each agent
  gets, so a change to what a check expects changes the brief too. `wl.rounds` reads the store and
  the marts and never writes them, and nothing in it talks to the network.
- The dashboard's page is `ui/dashboard/` (plain scripts, linted by Biome, not built); its data
  come from `wl.rounds.dashboard`. Words about a particular company (glossary entries, source
  hosts) go in the workspace's own files, never here.
- "watchlist-data" is what the research pages call this project's store when they cite it
  (`STORE_NAME` in `wl.rounds.claims`), so the data briefs, the briefs and the dashboard keep that
  name; the project itself is market-watchlist.
- Run `wl round names` before a commit: this repo is public and the watchlist is not.
- The owner's own files (the list, trades, `selection.yaml`, `financials/`, `research/`,
  `industries/`, `candidates/`) are in the folder `WL_PRIVATE_DIR` names, by default this
  checkout. Read and write them where `Settings` says (`settings.research_dir` and so on), never
  at a fixed path; a change to them is committed in that folder's own repo, never here.
- Do not commit `.env`, `data/`, `exports/`, `financials/`, `research/`, `industries/`,
  `candidates/`, `selection.yaml` or `trades.yaml`.
