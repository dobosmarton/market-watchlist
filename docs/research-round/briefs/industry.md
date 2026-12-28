# Brief: define industries, peers and industry trends for the decision score

> Coordinator: fill in `<workspace>`, `<repo>` and `<private>`, and name the industries. Each quarter the research round revisits the readings (step 3
> below) and checks the peer lists.

The watchlist gets a decision score per company. Two of its parts need what you write here:
**price against the industry** (the company's multiple against the median of real peers) and
the **industry's outlook**, read twice and kept apart: the **long-term trend** (5-10 years)
and the **hype cycle** (the market's mood over months). You write one industry file per
narrow industry, in
`<private>/industries/<key>.yaml`.

Read first:
- the format, with every field explained:
  `<repo>/industries.example/widgets-eu.yaml`;
- each assigned company's research page
  `<workspace>/companies/<slug>.md` (business, thesis,
  latest research update) and its research notes
  `<private>/research/<slug>.yaml`.

## 1. The industry

- `key` is the file name: lower-case words and dashes, narrow and descriptive
  (`industrial-pumps`, `nordic-telecoms`).
- `sector`: the broad market sector, one of the eleven listed in
  `industries.example/widgets-eu.yaml`; the dashboard shows from it what the list covers.
- `name`, `region` (where the companies actually compete: `Global` for shipping, a country
  or region for telecoms and utilities), `companies` (the watchlist slugs you were given for
  it).
- `cyclical: true` when earnings swing with a cycle that is visible over 5-10 years
  (shipping rates, steel spreads, truck builds). Then the company is compared with its own
  past on an average of several years' EBITDA, so a peak year does not look cheap.
- `metric`: what the industry is normally valued on. `ev_ebitda` for most industrial,
  transport, telecom, utility and steel companies; `pe` for banks, brokers and insurers
  (EBITDA means nothing there); `ev_sales` for companies that are loss-making or whose
  profits are far below their eventual level (high-growth software, young technologies).
  All companies in one file share the metric.
- `benchmark`: the closest row of the aggregated industry tables (Damodaran, NYU Stern) and
  the region to read it from: `US`, `Europe`, `Japan`, `Global`, `Emerging`, `Rest`
  (Australia, New Zealand and Canada), `China` or `India`. Use the exact name from this list:

  Advertising; Aerospace/Defense; Air Transport; Apparel; Auto & Truck; Auto Parts; Bank
  (Money Center); Banks (Regional); Broadcasting; Brokerage & Investment Banking; Building
  Materials; Business & Consumer Services; Cable TV; Chemical (Basic); Chemical
  (Diversified); Chemical (Specialty); Computer Services; Computers/Peripherals;
  Construction Supplies; Diversified; Electrical Equipment; Electronics (General);
  Engineering/Construction; Environmental & Waste Services; Financial Svcs. (Non-bank &
  Insurance); Green & Renewable Energy; Information Services; Investments & Asset
  Management; Machinery; Metals & Mining; Office Equipment & Services; Oilfield
  Svcs/Equip.; Packaging & Container; Power; Semiconductor; Semiconductor Equip;
  Shipbuilding & Marine; Software (Internet); Software (System & Application); Steel;
  Telecom (Wireless); Telecom. Equipment; Telecom. Services; Transportation; Transportation
  (Railroads); Trucking; Utility (General)

## 2. The peers

Comparable-company practice:
- **Same business model and end market** as the watchlist company: what it sells, to whom,
  how it earns. A diversified group is a peer only if the comparable business is most of it.
- **Same region** when the market is regional (telecoms, utilities, rail suppliers in
  Europe); worldwide when it is global (shipping, steel, software). Prefer the company's
  own listing region when a choice remains, because valuation levels differ by market.
- **Similar size** where possible (within roughly a fifth to five times the market cap).
- **Five to eight listed peers**, so that at least three have usable figures. Name the
  companies the watchlist company itself, its annual report or brokers name as competitors.
- Exclude (with `exclude: <reason>`, keeping the line) a company under a takeover offer, in
  restructuring, or whose figures are distorted by a one-off. Never add another watchlist
  company as a peer.
- Each peer needs its **Yahoo symbol** (with the exchange suffix: `.OL` Oslo, `.DE` Xetra,
  `.PA`, `.AS`, `.L`, `.ST`, `.HE`, `.CO`, `.T` Tokyo, `.KS` Korea, `.TO` Toronto, none for
  the US). Check every symbol (step 5). If Yahoo's figures for a peer are plainly wrong or
  missing and you have a better figure from its report, type it in as `value` with
  `value_source_url` and `value_as_of`.

## 3. The two readings, kept apart

**Long-term trend** (`long_term`): the structural outlook for the industry's profits over
5-10 years. Ignore share prices and sentiment here. Look at demand growth against the
economy, supply and capacity (order books, new entrants), regulation and policy,
technology substitution, pricing power.

| level | meaning |
|---|---|
| strong_tailwind | demand grows well above the economy for years on structural drivers, and supply or regulation lets profits follow |
| tailwind | demand grows above the economy, or the industry's structure is improving |
| neutral | grows with the economy, or the drivers offset each other |
| headwind | demand stagnates or shrinks, lasting overcapacity, adverse regulation or substitution |
| strong_headwind | the market shrinks, or overcapacity will compress returns for years |

Sources: industry bodies and statistics (for example Clarksons, BIMCO, IEA, worldsteel,
GSMA, UIC, ITF), regulators, long-range plans and capital-markets-day targets of the
leading companies, reputable research. 2-4 dated items, each with its link.

**Hype cycle** (`hype`): how much enthusiasm is already in the prices, over the last 3-18
months. This is about the market's mood, not the business.

| level | meaning |
|---|---|
| none | normal attention; peer valuations near their own history |
| building | rising attention; peer prices clearly outrunning earnings; multiples rising above their history |
| peak | extreme: peer valuations in the top of their own history, 12-month price runs far above the market on a story, heavy share issuance or IPOs, saturation in mainstream media |
| deflating | after a peak: prices falling, the story questioned, multiples coming down but still above history |
| washed_out | gloom: peer multiples near the bottom of their own history, the industry shunned, whatever the long-term trend |

Measures: the peer group's 12-month share price change (step 5 prints it) against the
market, its multiples against their past where you can find them, the pace of IPOs and
share issuance, news intensity. 2-4 dated items with links. Most industries most of the
time are `none`; say so plainly when that is the case.

Both readings: `summary` is one or two plain sentences, `reviewed` is today's date.

**Sector series.** Some industry files name `series:`, the commodity or freight prices the
industry moves with (the owner chooses them; leave that list as it is). Where the industry
file names `series:`, a reading's evidence cites the series' figures from the store, never a
price from memory or a search: `marts.series_moves` gives each series' last close with its
date and its 1-, 3- and 12-month changes. Quote the date, and say so when the series is a
proxy (a fund standing in for a price nobody publishes free; its `name` says `proxy`). Read
them from `<repo>`:

```
uv run python -c "
from wl.settings import Settings
from wl.store import Store
with Store.open(Settings(), read_only=True) as s:
    for r in s.query('SELECT symbol, name, date, close, ccy, change_1m_pct, change_3m_pct, change_12m_pct FROM series_moves WHERE industry = ?', ['<key>']):
        print(r)"
```

and write each figure you use as one evidence item, dated by the close:

```yaml
    - claim: Copper (HG=F) closed at 4.85 USD on 2030-03-14, 12.0% above its close three months earlier (watchlist-data, Yahoo daily closes).
      date: 2030-03-14
      source_url: https://finance.yahoo.com/quote/HG=F/
```

## 4. Rules

- Never invent a figure or a source. Say "not verified" in a summary rather than guess.
- No em dashes; plain, short sentences; no hype words.
- Do not send any personal detail in requests. Do not edit any other file.

## 5. Check your work

From `<repo>`, for each file:

```
uv run python -c "
from datetime import date
from pathlib import Path
from wl.sources.industries import parse_industry
from wl.sources.yahoo_figures import fetch_figures
f = parse_industry(Path('<private>/industries/<key>.yaml'))
print(f.industry.key, f.industry.metric, [m.slug for m in f.members])
for p in f.peers:
    try:
        y = fetch_figures(p.symbol, None, date.today())
        print(p.symbol, y.name, y.ccy, y.fin_ccy, round(y.market_cap / 1e9, 1), 'bn',
              'ebitda', y.ebitda, 'net income', y.net_income, '52w', y.change_52w, p.excluded or '')
    except Exception as e:
        print(p.symbol, 'FAILED', e)"
```

Every peer must resolve to the company you meant, with a market cap. Replace a symbol that
fails. Do not run `wl refresh`.

## What to return

Per industry, at most 6 lines: key, companies, region, metric, cyclical; the peers (name and
symbol, excluded ones with the reason); the benchmark row; the long-term level and hype level
with one-line reasons; anything unverified.
