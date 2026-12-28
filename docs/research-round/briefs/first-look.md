# Brief: a first look at a candidate for the watchlist

> Coordinator: fill in `<workspace>` and `<repo>`. One agent per shortlisted company (README step 11), at most five a round. Give
> each the values under "What you get". The second opinion follows with
> `second-opinion.md`, by an agent that wrote no look.

You decide whether one company deserves a place on a personal watchlist built for long-term
value investing: good businesses, held for years, bought below what they are worth. The list
has a few dozen places. A company you promote is researched in full every few weeks and may push a
weaker one out, so the bar is a business you would still want to follow in five years.

A screen found it cheap against its peers. Your job is to find out **why it is cheap**: a
price below the value of a sound business is a promote; a price that fairly reflects a worse
business is not.

## What you get

- `name`, `yahoo` (its Yahoo symbol), `industry` (the key of its industry file), `found_by`;
- `buyable`: `true` or `false` when the coordinator checked the owner's broker, else `unknown`;
- `screen`: its multiple, its peers' median, its market cap and the industry's readings;
- `today`, as YYYY-MM-DD.

Read `watchlist-data/candidates.example/widget-ag.yaml` (the format, every field explained) and
`watchlist-data/industries/<industry>.yaml` (its peers and the industry's readings), where
`watchlist-data/` is `<repo>`. If `candidates/<slug>.yaml` exists there,
read its earlier looks: say what changed since.

## What to find out

Work from the company's latest annual report and its latest results release, opened and read.
Answer each question with a figure and its source:

1. **The business**: what it sells, to whom, and what keeps competitors away.
2. **Earning power**: revenue, operating margin, free cash flow and return on capital over the
   last five years. Is today's profit normal, a peak or a trough?
3. **The balance sheet**: net debt against EBITDA or operating cash flow, maturities, and
   whether the share count grows.
4. **Why it is cheap**: the market's worry in one sentence, and the evidence for and against it.
   Check for what makes the multiple misleading: a one-off gain, a pending takeover or spin-off,
   a holding structure, minority stakes, a second share class. The screen's multiple can rest on
   last year's report: work it out again on the latest twelve months and the latest net debt.
   Check the peers too: when most of its sales come from another business than theirs, compare it
   with the closest listed company in that business and say so.
5. **What could go wrong** for good: the one or two risks that would break the business.

A takeover offer, an accounting investigation, or a multiple that is low only because of a
one-off is a `drop`.

## What you write

One file, `<repo>/candidates/<slug>.yaml`,
where `<slug>` is its ticker in lower case, letters, digits and dashes (the slugs in
`watchlist.yaml` show the style; pick another when that one is taken there). A file that
exists gets one more look at the end of `looks`.

- `buyable`: as given; leave the line out when it is `unknown`. A company the owner cannot buy yet
  is held to the same bar: it is followed for the day the broker adds it.
- `verdict`: `promote` (worth a place now), `watch` (a sound business, but the question under 4
  is open or the price is not low enough) or `drop` (it is left alone for 180 days).
- `case_for` and `risks`: two or three sentences each, with the figures that carry them.
  `case_for` is shown to the owner as the reason the company joined, so it must stand alone.
- `next_results`: the next results day the company announced, or an estimate.
- `sources`: one entry for every figure in `case_for` and `risks`: the claim, the page it stands
  on and a short quote copied from that page. Primary sources: the company's reports and
  filings, an exchange or a regulator.
  Put each claim and quote in double quotes, since a colon inside breaks the file otherwise.
  For a figure you worked out yourself, source each input and write "our sum" beside it.
  The screen's own multiples need no source; say "screen". For a table cell, quote its row label
  and value. SEC pages open with the web-fetch tool or data.sec.gov, not with a plain `curl`.
  A call transcript or press article supports context, never the figure that decides the verdict.
- `entry`, for a promote: the full watchlist entry. Find the ISIN, CIK, LEI and fiscal year end
  with the watchlist server's `lookup_company` tool (without it, from the company's own filings,
  the SEC's company list and search.gleif.org), and copy the form of an entry of the same
  market from `watchlist-data/watchlist.yaml`. `sources.financials` is `sec` for a company that
  files annual reports with the SEC, `esef` for an EU, EEA or UK issuer
  whose reports are on filings.xbrl.org, `manual` for a German one or any other.

Leave out `second`: another agent writes it. Then check that the file loads, in
`<repo>`:

```sh
uv run python -c "from pathlib import Path; from wl.sources.candidates import load_entry; print(load_entry(Path('candidates'), '<slug>'))"
```

It prints the entry, or, for a `watch` or `drop` without one, ends in a traceback whose last line says `no watchlist entry`: that is a pass.
Any other error is yours to fix.

Write in plain English: short sentences, figures with their unit and period, commas or colons
where you would put an em dash. A figure you could not verify stays out. Send outside services
only the company's public name and ticker. Edit no other file, and run no `wl refresh` or
`wl select`.

## What to return

At most five lines: the slug and verdict; why it is cheap; the two figures that decided it;
the main risk; anything you could not verify.
