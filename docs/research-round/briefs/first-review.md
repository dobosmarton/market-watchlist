# Brief: first research page for a company new on the watchlist

> Coordinator: fill in `<round>` (the round date, YYYY-MM-DD), `<workspace>` (the folder with the
> pages), `<repo>` (this checkout) and `<private>` (its private files) as absolute paths before you send this.
> Name two model pages too: the latest first page, and a mature one. One agent takes one or a
> few companies.
>
> Before (in `<repo>`): `uv run wl round start <round>`, unless a round of that date has started,
> then `uv run wl round scope <round>` and `uv run wl round data-briefs <round>`. A company never
> reviewed is `full` (trigger `stale`), and its brief starts from the close about three months
> back. After: `uv run wl round pages <round> --first`, `uv run wl refresh research` and
> `uv run wl round check <round>`. The industry files come from `industry.md` and
> `peer-check.md`; README rows and Notion pages are the coordinator's, in the same pass (the
> Notion export stops on a page without an address).

You are writing the first research page for a company that was just added to a personal stock
watchlist. The workspace is `<workspace>`. Today is
`<round>`. The snapshot close is the latest one in the owner's price data; the data brief names
it.

Read first, in full:
- `README.md` (the research rules and the latest cross-company read);
- the latest first page the coordinator names (`companies/<model>.md`): your model for the first
  update, the first two evidence-log rows, and the research and event notes files beside it;
- the mature page the coordinator names, for tone and the level of detail of a quarter's review;
- `<repo>/research.example/acme.yaml` (the research file format) and the header of any
  file in `event_notes/` (the event notes format).

For each company you also get a data brief from the owner's price pipeline (watchlist-data):
`<workspace>/rounds/<round>/briefs/<slug>.md`, with the
snapshot close (venue and data source), the change over the last three months, the 52-week range, returns, market cap and ratios, and signals (price
events, SEC filings, insider trades from Form 4s, results and dividend dates). Use these numbers
for the price snapshot and cite them as "watchlist-data (<source> daily close, <venue>)". The ratios
come from filed financials and can lag or be distorted by one-off items; label their basis
when you use them. Do not query any other local database.

Where the store has them, the brief also gives Yahoo's consensus, the last quarter's EPS
against its estimate and the short interest: Yahoo's figures, not filed facts, cited as
"watchlist-data (Yahoo consensus, <date>)" and never the basis of a check. For a biotech with
trials it lists them under `## Trials`, each with its ClinicalTrials.gov link, a primary
source for the trial's status and dates (a registry's estimated completion is the sponsor's
estimate, not an announced readout date). For an industry that follows a commodity or freight
series, `## Sector series` gives the last close and its changes; quote them with their date.

## What to write for each company (four files, nothing else)

### 1. The page `companies/<slug>.md`

Exactly these sections, in this order (copy the fixed texts word for word):

1. `# <Company name> (<TICKER>)`
2. A blank line, then the header line:
   `**Research status:** <latest period> reviewed · **As of:** <round> · **Theme:** <Sector / sub-theme>`
3. `## Business and market question`: write `Introduction pending.` and a blank line, then
   `**Thesis to test:** <one question>`. The coordinator then has the introduction and its
   key-facts line written with `introduction.md` and `wl round apply-intros`.
   The question is what has to be true for this to be a good long-term investment, and it
   must be testable with reported figures.
4. `## Signals to track`: one line, the 5 to 8 measures that answer the thesis question.
5. `## Risks to investigate`: one line, the main risks.
6. `## Research update: <round>` (colon form, exactly). Its parts, each label in bold and
   alone on its own line, in this order:
   - `**Latest period reviewed:** <period>, reported <date>. Next report: <date or estimate> · **Primary source:** [<title> (<date>)](<url>)`
   - `**Reported evidence**`: the latest quarter and the last full fiscal year: revenue and its
     growth, operating result (GAAP; adjusted only labelled as such), net result, cash flow,
     cash and debt, share count and dilution, guidance. Against the prior year and against
     guidance or consensus where a source gives it.
   - `**News since last update**`: there is no earlier update, so cover roughly the last three
     months: contracts, guidance, capital actions, management,
     regulation, analyst actions with the broker named, and notable insider trades or
     5%-holder filings from the data brief. Write "(first update; covers about <start> to
     <round>)" in plain text on the line below the label, never on the label's line.
   - `**Price and market snapshot**`: the snapshot close, the three-month change, the
     position in the 52-week range, market cap, and the ratios with their basis.
   - `**Interpretation (inference)**`: one paragraph that opens with `**Initial view: open.**`,
     then what the evidence says about the thesis question so far, what would **strengthen**
     it and what would **weaken** it.
   - `**What to check next**`: the next report date (with a source, or say it is an estimate)
     and 3 to 5 specific, testable items with thresholds.
7. `## Data and visuals`, then this sentence (with the slug filled in):
   ``Store chart images, source data and other exhibits in [`assets/<slug>/`](../assets/<slug>/). See the [exhibit guide](../assets/README.md) for naming and source notes.``
8. `### Metric history`, the sentence "Add one row per metric and reporting period. Preserve
   the source and basis so future periods remain comparable.", then the table
   `| Period end | Metric | Value | Unit / basis | Source | Comparability note |`
   (alignment row `| --- | --- | ---: | --- | --- | --- |`). One row per key figure you
   reported in step 6 (latest quarter and last fiscal year), one row per guidance figure, and
   one row for the snapshot close from the data brief.
9. `### Charts and exhibits`: "Suggested first charts:", two numbered chart ideas that serve
   the thesis, then the sentence "Add rendered charts or links to source files here, with a
   caption stating the period, units, source and update date."
10. `### Peer and market comparison`, with this placeholder table (peers live in the industry
    files):
    `| Company / market measure | Metric | Period | Value | Source | Comparison caveat |`,
    `| --- | --- | --- | ---: | --- | --- |`, `| — | — | — | — | — | — |`
11. `## Evidence and decision log`: the table `| Date | New evidence | Source | Effect on assessment |`
    with exactly two rows dated <round>:
    - `| <round> | Added to the watchlist (<group>; <theme>); research question defined. | [Official investor relations](<url>) | Scope only; no investment conclusion. |`
    - `| <round> | Reviewed <period(s)>. Also reviewed: <the main items>. | <sources> | Initial view open; <the central question in a few words>. Valuation open. |`
12. `## Next full review`: copy the paragraph from the model page word for word.

Do not add a "Market data snapshot" section.

### 2. The research notes file `<private>/research/<slug>.yaml`

New file, in the layout of the model's (its three comment lines,
adapted: "Research notes: <name> (<TICKER>). The format is explained in
research.example/acme.yaml." and "Started on <round> with the company's first page."):
- `thesis`: what has to be true, in one or two sentences, with the figures that test it.
- `reviews`: exactly one, `date: <round>`, `change: first review`, `period` (the latest
  reported period), a one-sentence `note` starting "Initial view open;", and `source_url`.
  It has no `grounds` key: a first review sets no view, so it rests on nothing.
- `checks`: 3 to 5, from your "What to check next": `id` (lower-case words and dashes),
  `added: <round>` (the day the check was written: today), a testable `question` with its
  threshold, and what answers it: `results_for`, the last day of the period whose results
  do (the report's own day comes from the calendar, so never type it), or `due`, for any other
  day the company announced or the question gives, or neither when nobody can date it (then say
  in "What to check next" what you wait for). Every check has `added`; the file does not load
  without it. A check looks like this (indent the items as the model's file does):

  ```yaml
  checks:
    - id: q4-net-revenue
      added: 2030-03-15
      question: Q1 2030 net product revenue at or above $40m, up from $31m in Q4
      results_for: 2030-03-31
  ```

- `events`: the next results date and any other dated event you found (capital markets day,
  regulatory decision, dividend), dated after `<round>`; `confirmed: true` only for a date
  the company announced, with its `source_url`.
- Check it loads: from `<repo>` run
  `uv run python -c "from pathlib import Path; from wl.sources.research import parse_note; parse_note('<slug>', Path('<private>/research/<slug>.yaml')); print('ok')"`
  and fix anything it reports.

### 3. The event notes file `event_notes/<slug>.yaml`

New file with the same four header comment lines as the model's. One entry for
every event in your research file, and for the next results date even if it is only Yahoo's
estimate (the data brief lists the dates the calendar holds; keep one entry per date and kind
there too):
- `date` (quoted, 'YYYY-MM-DD') and `kind` exactly as in the calendar;
- `why`: in one or two plain sentences a reader without a finance background can follow, what
  the event is and why it matters for this company;
- `watch`: what we are looking for, with the thresholds from the checks.

### 4. The exhibits folder

Create the empty file `assets/<slug>/.gitkeep`.

Edit nothing else: not README.md, not other companies' files, not the industry files, not
Notion.

## Research and sourcing rules

- Use web search, and the web-fetch agent or tool to read pages. Prefer primary sources:
  company IR releases and reports, SEC filings (10-K, 10-Q, 8-K), exchange notices. Link every
  material fact to a dated source. Secondary press is fine for analyst actions and price
  reactions; say so.
- Never invent a figure. If you cannot verify something, write "not verified" or leave it out.
- Separate reported facts, management guidance and your own inference.
- Name one-off items that distort a ratio: a gain on a sale, a fair-value gain, a tax benefit,
  an impairment. Say what the ratio would be without them only if a source gives the figure;
  otherwise say the ratio is not meaningful and why.
- A company without revenue has no meaningful P/E, EV/EBITDA or EV/Sales; say so, and follow
  cash, the quarterly cash use and how long the cash lasts on the company's own disclosure.
- Keep money in the reporting currency and prices in the quote currency of the listing.
  Analyst targets and ratings are opinions; attribute them.
- Do not send the owner's email or any personal detail in requests.

## Style

- Plain, specific, short sentences, numbers with units and dates, as in the existing pages.
- No em dashes (—) in anything you write, except the placeholder cells of the peer table. Use
  commas, colons, parentheses or full stops. En dashes in numeric ranges and the minus sign are
  fine.
- No filler or hype ("notably", "robust", "delve", "it's worth noting", "key takeaway").

## What to return to the coordinator

For each company, at most 8 lines: slug; the status line you set; the thesis in one sentence;
the 2-3 headline figures with the period; the central question of the initial view; the
checks (ids); the next results date and its source; and anything unverified. Their industry
files already exist in watchlist-data; do not propose or edit one.

## What to follow, by kind of company

- **Drug developer with a product on the market**: net product revenue per product and its
  quarterly growth, the launch against guidance, operating expenses, cash use per quarter and
  how long the cash lasts, debt and royalty financing, and the share count.
- **Clinical stage, no product revenue**: P/E, EV/EBITDA and EV/Sales are not meaningful. Follow
  cash and investments, the quarterly cash use and the company's own runway guidance, the trials
  and their readout dates, regulatory dates (PDUFA, filings) and the share count (offerings, ATM
  use).
- **Collaboration income and milestones** can swing a quarter: name them, and keep them apart
  from product sales.
- **Dated events matter most for both**: trial readouts, PDUFA dates, advisory committees and
  medical congresses with a scheduled presentation. Put each one with an announced date in the
  research file's `events` and the event notes file.
