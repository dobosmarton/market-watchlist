# Brief: type our companies' one-off gains as `adjustments:`

> Coordinator: fill in `<repo>` and `<private>`, and name the companies. Our companies' EBITDA is operating profit plus D&A plus write-downs,
> taken from their filings. A one-off gain inside operating profit (a business sold, a
> bargain purchase) inflates it and no filing tags it, so it is typed by hand and the app
> takes it off that year's EBITDA. The peers' typed figures do the same (peer-check.md).

You check your assigned companies' **latest two fiscal years** and type what you find under
`adjustments:` in
`<private>/financials/<slug>.yaml`.
The format is documented in
`<repo>/financials.example/sap.yaml`
(the comment on `adjustments:`). Read it first.

```yaml
adjustments:
  - period_end: 2025-12-31          # the fiscal year end, as the annual report gives it
    source_url: https://...         # the annual report or filing that shows it
    one_off_gains: 120              # in the file's money_unit; gains +, losses -
    note: gain on the sale of a subsidiary, in other operating income (note 7)
```

## What counts

Gains (+) or losses (-) **inside operating profit** from disposals or remeasurements of
businesses or non-current assets (a subsidiary or division sold, a stake revalued on gaining
control, a property or vessel sale gain shown as its own line or in a note), and
bargain-purchase gains. Net a year's items into one entry per fiscal year, and list each in
the note.

Not: restructuring, litigation, impairments and their reversals (the app adds those back
from the filings already), anything below operating profit (finance income, the share of
associates, discontinued operations), and ordinary trading. Only material items: leave out
anything under 2% of that year's EBITDA (operating profit plus D&A plus write-downs).

## The file

- If the file exists, add an `adjustments:` list at the end and change nothing else. Use its
  `money_unit`. Read its comments first: when its typed `years:` already exclude a gain (the
  comment says so), do not type that gain again.
- If it does not exist, create it with only these keys:
  `currency` (the company's reporting currency, given in your assignment), `money_unit`
  (`millions` unless the amounts need another), `shares_unit: millions`, and
  `adjustments:`. A file with only adjustments is valid.
- No file and nothing found: create nothing.

## Sources

The company's own annual report or filing (10-K, 20-F, 40-F, ESEF annual report): the income
statement, the notes on other operating income and expenses, and the segment or
alternative-performance-measure reconciliation (which often lists such items). No
aggregators as the source. Never invent a figure.

## Check your work

From `<repo>`:

```
uv run python -c "
from pathlib import Path
from wl.config import load_watchlist
from wl.sources.manual import parse_report
company = load_watchlist(Path('<private>/watchlist.yaml')).get('<slug>')
for f in parse_report(company, Path('<private>/financials/<slug>.yaml')):
    if f.tag == 'one_off_gains': print(f.period_end, f.value)"
```

It must print your entries and raise no error. Do not run `wl refresh` or `wl build`.

## What to return

Per company: each fiscal year checked, what you typed (amount, what it is, where the report
shows it) or "none found", and anything unverified.
