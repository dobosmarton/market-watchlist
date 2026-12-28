# Brief: type peers' reported figures into the industry files

> Coordinator: fill in `<repo>` and `<private>`, and name the industry files. The data source's EBITDA follows
> other definitions for many companies, so peer multiples built on it can be far off. Once three
> peers in an industry carry figures from their own annual reports, the app compares the industry
> on those instead, and values our company on its own report the same way.

You add a `reported:` block to every peer that is not excluded, in your assigned files in
`<private>/industries/<key>.yaml`.
The block is documented in
`<repo>/industries.example/widgets-eu.yaml`
(the peer "Gadget plc"). Read it first. Change nothing else in the files.

```yaml
    reported:
      period_end: 2025-12-31       # the end of the latest fiscal year with a published report
      ccy: EUR                     # the currency of the report
      unit: millions               # units | thousands | millions | billions, for every amount
      revenue: 1250
      ebitda: 210
      net_income: 95
      cash: 120
      debt: 380
      short_term_investments: 60   # optional, see below
      one_off_gains: 15            # optional, see below
      source_url: https://...      # the annual report (PDF or online), or the filing
```

## Definitions (the same as for our own companies, so the multiples compare)

- `ebitda` = operating profit (EBIT as reported) **plus** depreciation, amortisation and
  impairment (write-downs of goodwill, intangible assets, property, plant and equipment and
  right-of-use assets) as shown in the **cash flow statement** (including depreciation of
  right-of-use assets). Add back only write-downs **inside operating profit**: under J-GAAP
  (extraordinary losses) and the Taiwanese format (non-operating items) they sit below it,
  so adding them would count them twice. Never inventory, receivable or equity-stake
  write-downs. Do not use a company's own "adjusted EBITDA"; a filer's own EBITDA
  line may be used as a cross-check, never as the source. Keep one-off gains **inside**
  `ebitda` and type them in `one_off_gains`: the app takes them off.
- `net_income` = profit attributable to owners of the parent.
- `cash` = cash and cash equivalents. `debt` = borrowings (bonds, bank loans, notes,
  **short-term borrowings and commercial paper**), current plus non-current, **without lease
  liabilities**. For banks and brokers (metric `pe`) leave `cash` and `debt` out.
- `short_term_investments` (optional; type it when the balance sheet has any) = deposits and
  securities held as cash outside cash and cash equivalents: short-term investments,
  marketable securities (current), time deposits over three months, current debt securities
  and money-market holdings. Not: anything already inside cash and cash equivalents,
  long-term or non-current investments, equity stakes, derivatives, receivables, restricted
  cash, or a catch-all "other financial assets" line unless its note shows it is deposits or
  debt securities (then type only that part). The app takes it off the enterprise value.
- `one_off_gains` (optional; type it when there is one) = gains (+) or losses (-) **inside
  operating profit** from disposals or remeasurements of businesses or non-current assets
  (a subsidiary or division sold, a stake revalued on gaining control, a property or vessel
  sale gain shown as a separate line) and bargain-purchase gains. Not: restructuring,
  litigation, impairments (already in `ebitda`), anything below operating profit (finance
  income, gains in associates or discontinued operations), or ordinary trading. Net the
  year's items into one figure and say in your report what each is and where the report
  shows it. The app takes it off the EBITDA.
- Use the latest **full fiscal year** with a published annual report . Not quarterly or trailing figures.
- Keep the report's currency and say the unit; do not convert.

## Sources

The peer's own annual report, or its regulatory filing (SEC 10-K or 20-F, ESEF report on
filings.xbrl.org, Japanese yuho or English annual report, Korean DART). No aggregators
(Yahoo, Macrotrends, StockAnalysis, MarketScreener) as the source of a figure; use them only
to sanity-check an order of magnitude. Never invent a figure: if you cannot find a report
for a peer, leave its block out and say so.

## Check your work

From `<repo>`:

```
uv run python -c "
from pathlib import Path
from wl.sources.industries import parse_industry
f = parse_industry(Path('<private>/industries/<key>.yaml'))
for p in f.peers:
    print(p.symbol, p.excluded or '', p.rep_period_end, p.rep_ccy, p.rep_ebitda, p.rep_net_income, p.rep_cash, p.rep_debt, p.rep_short_term_investments, p.rep_one_off_gains)"
```

Every non-excluded peer should print a period end. Then compare the EBITDA you typed with
Yahoo's (`from wl.sources.yahoo_figures import fetch_figures`) and explain any gap of more
than 30% in one line in your report (a different definition, a different period, a merger).

## A peer that already has figures

When a peer already has a `reported:` block, complete it from the **same report and period_end**:

1. Add `short_term_investments` when the balance sheet has any (every EV industry).
2. In `ev_ebitda` industries, add `one_off_gains` when operating profit has any.
3. Check `debt` includes short-term borrowings and commercial paper, and `ebitda` includes
   impairments as the cash flow statement shows them; correct the figure where it does not,
   and say so in your report with the old and new value.

Leave a field out rather than typing 0 when the report has none; say in your report which
peers have none. Keep the block's `unit`; change nothing else in the files.

## What to return

Per industry: each peer with its period end and the EBITDA (or net income) you typed against
Yahoo's, and the reason for large gaps; peers you could not cover; anything unverified.
Edit only the `reported:` blocks of your assigned files.
