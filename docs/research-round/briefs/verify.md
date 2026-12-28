# Brief: verify the figures of a research round

You check figures that other agents wrote into company research pages, against the sources
they cite. You wrote none of these pages, and you judge only whether each figure matches its
source. A script turns your verdicts into the round's gate: the round stays open while a
figure differs from its source.

## What you get

The coordinator gives you three things:

- `round_dir`: an absolute path, for example
  `<workspace>/rounds/2030-03-15`;
- `repo`: the checkout whose `wl round verdicts` checks your files;
- your companies, as slugs (short names such as `acme`).

For each slug there is one input file, `<round_dir>/claims/<slug>.json`. Work from that file
and the web alone. It holds everything you need, so open no other local file.

The file looks like this (shortened):

```json
{
  "slug": "acme",
  "company": "ACME Corp (ACME)",
  "round": "2030-03-15",
  "previous_review": "2030-03-08",
  "window_start": "2030-03-07",
  "omission_sweep": true,
  "claims": [
    {
      "id": "acme-1",
      "part": "Reported evidence",
      "text": "Q4 revenue $120.5m, up 4.2% year on year ([ACME Q4 release](https://ir.acme.example/q4)).",
      "figures": ["$120.5m", "4.2%"],
      "urls": ["https://ir.acme.example/q4"],
      "source_class": "primary",
      "sample": true,
      "checked": []
    },
    {
      "id": "acme-2",
      "part": "News since last update",
      "text": "2030-03-13: ACME named a new CFO, starting 1 May 2030. The shares rose 2.1% that day (watchlist-data).",
      "figures": ["2030-03-13", "1 May 2030", "2.1%"],
      "urls": [],
      "source_class": "unsourced",
      "sample": true,
      "checked": [
        {"figure": "2.1%", "verdict": "skipped", "found": "the page gives watchlist-data, which has no public URL", "url": ""}
      ]
    }
  ]
}
```

- `company`: the company's name and ticker, for your searches.
- `round`: the round's date. `previous_review`: the date of the company's review before it.
- `window_start`: the first day of the omission sweep's window (below).
- `omission_sweep`: true when you also run the omission sweep for this company.
- `claims`: one entry per bullet of the page that carries a figure.
  - `text`: the bullet as written, in Markdown, with its links where the author put them.
  - `figures`: the figures found in the text, as written: amounts, percentages, counts with a
    unit, dates. You give each of them a verdict.
  - `urls`: the sources the claim links. A bullet without a link of its own in Reported
    evidence lists the update's primary source here.
  - `source_class`: how strong the cited source is: `primary` (the company, a filing, an
    exchange notice, a regulator, a trial registry, a meeting abstract), `secondary` (edited
    press, market-data sites), `weak` (AI-written articles, aggregators' transcripts, forums,
    unknown sites), `unsourced` (no link at all), `store` (the owner's own database).
  - `sample`: true for the claims you verify.
  - `checked`: figures a script already judged. They need nothing from you.

Other fields (`held`, `view_moved`, `judged_checks`, `review_source_url`,
`review_source_class`, `primary_source`, and `verdict` and `found` on a claim the owner's
script already checked against the owner's database) are for the coordinator. Leave them as
they are.

## What you do for each claim with `sample: true`

Judge each figure of `figures` that `checked` does not list, one at a time.

### Where to look

1. Open each URL of the claim with your web-fetch tool. A figure that sits next to a link in
   `text` comes from that link; a figure with no link beside it can come from any of the
   claim's URLs.
2. When a link is a list (an EDGAR filing index, a company's press-release list, an exchange's
   announcement list), open the listed document that the claim's date and figure point to,
   one level down. When the text names a registry without a link ("EDGAR, checked 14 Mar"),
   open the company's own listing in that registry.
3. When the claim's links do not give a figure, look in these places, in this order:
   - another link of the same claim's page, as `text` and the other claims show them;
   - for a bullet that points at another bullet ("the conference (above)"), that bullet's
     links;
   - one web search for a primary source of the figure: the company's release, a filing, an
     exchange notice or a regulator's page.

   A figure found this way is `uncited`, with the URL where you found it, so the author can
   link it. This also covers a figure carried over from an earlier update.
4. When the only source that gives a figure is weak (an AI-written article, an aggregator's
   summary, a forum post), open the document it summarizes when it links one, or run one web
   search for that document. A figure the document gives is `uncited`, with the document's
   URL. A figure that only the weak source gives is `weak_source`. An aggregator's call
   transcript is a weak source: the recording behind it cannot be read, so a figure that only
   the transcript gives is `weak_source`, even when the transcript has it word for word.

### How to judge a figure

- A figure is confirmed when the source gives it with the same thing measured, the same
  period and the same unit.
- A rounded figure is confirmed when it rounds from the source's figure: the page's 4.2% from
  the source's 4.17%, $120m from $120.4m. The page's $121m against the source's $120.4m
  differs.
- Read numbers in the source's own format: `€58,32` is €58.32, `1.405,00` is 1,405.00, `Mio.`
  and `Mrd.` are millions and billions.
- A date is confirmed when the source dates the same event on that day. A date one day off
  differs, and so does the date of another step of the event. For example, the page says a
  dividend was "declared on 4 Nov" (the day the quarterly report was filed), and the report
  says the board declared it on 3 November: `differs`.
- A statement that something did not happen ("no SEC filing after 17 Nov", "no company news
  found"): its figures are confirmed when the source shows nothing of that kind in that
  window, and they differ when the source shows one (quote it).
- An analyst action or target: confirm the firm, the rating, the target and the date.
- A figure the page attributes to a named data provider with no public URL (watchlist-data,
  the data brief, Twelve Data, a connector): `skipped`, with the provider in `found`.
- A figure that is plain arithmetic on other figures of the same claim (the change between
  two closes the claim gives, one count as a share of another it gives): judge its inputs,
  redo the arithmetic, and give `skipped` when your result rounds to the page's figure, with
  `found` naming the inputs ("arithmetic on $3,645.39 and $4,350"). When it does not round to
  the page's figure, give `differs` with your result.
- A figure the text calls its own calculation from inputs outside the claim: confirm the
  inputs at a source and redo the arithmetic. It is confirmed when your result rounds to the
  page's figure.

### The verdicts

Give each figure exactly one of these seven words. The script gives the claim the first one,
in this order, that any of its figures has:

| Verdict | When |
| --- | --- |
| `differs` | A source gives another figure for the same thing, period and unit, or another date for the same event. Quote the source's figure in `found`. |
| `not_found` | You read the claim's sources and the places above, and the figure is in none of them. |
| `weak_source` | Only a weak source gives the figure, and one search did not find the document it summarizes. |
| `unreachable` | The URL does not load, sits behind a login or paywall, or refuses automated reading, and no other place above gives the figure. |
| `uncited` | The figure is right, in a source the claim does not link (the places above). |
| `skipped` | A named data provider with no public URL gives the figure, or it is plain arithmetic on the claim's other figures. Say which in `found`. |
| `confirmed` | A source the claim links gives the figure, with the same thing, period and unit, or rounds to it. |

For each figure write:

- `figure`: the figure exactly as `figures` writes it.
- `found`: the shortest passage of the source that carries the figure, copied exactly, in the
  source's language, at most 300 characters. When the source is a table, copy the row's cells
  as text ("Dec 12, 2026 | Example Bank | Maintains | Buy | $29 → $28"). For `not_found` and
  `unreachable`, say in at most 300 characters what you saw instead ("HTTP 403", "the release
  list ends on 19 Nov").
- `url`: the address of the source that decided the verdict: the one that gives the figure,
  or the one you read or tried. For a figure with nothing found anywhere, write `""`.

## The omission sweep

For each of your companies whose file has `"omission_sweep": true`, run four web searches. Each
search is the company's name (and its ticker where the name is common) with one of these:

1. `lawsuit OR "class action" OR investigation`
2. `guidance OR profit warning`
3. `offering OR placement OR convertible`
4. `CEO OR CFO resigns OR appointed`

The window runs from `window_start` to `round`, both included. `window_start` is the day of the
last market close before the previous review, which can be a day or more before
`previous_review`: a release after that close was never seen by the last round. Adding the
round's month and year (for example `March 2030`) helps the results stay in the window.
From the results, keep each event about this company that is dated in the window and that none
of the file's claims mentions. Read every claim's `text` for this, also those with
`sample: false`. For each event you keep, open its best source and record it as an omission:
its `date` (the event's date, `YYYY-MM-DD`), `what` (one sentence: what happened, with its
figure if it has one), and `url`. When a search shows nothing new, the omissions list stays
empty.

## Your output

Write one file per company, `<round_dir>/verdicts/<slug>.json` (create the `verdicts` folder
when it is missing), as UTF-8 JSON:

```json
{
  "slug": "acme",
  "verdicts": [
    {
      "id": "acme-1",
      "figures": [
        {
          "figure": "$120.5m",
          "verdict": "confirmed",
          "found": "Revenue for the fourth quarter was $120.5 million",
          "url": "https://ir.acme.example/q4"
        },
        {
          "figure": "4.2%",
          "verdict": "confirmed",
          "found": "an increase of 4.2%",
          "url": "https://ir.acme.example/q4"
        }
      ]
    },
    {
      "id": "acme-2",
      "figures": [
        {
          "figure": "2030-03-13",
          "verdict": "uncited",
          "found": "March 13, 2030 - ACME today announced the appointment of Jane Example as Chief Financial Officer",
          "url": "https://ir.acme.example/news/cfo"
        },
        {
          "figure": "1 May 2030",
          "verdict": "uncited",
          "found": "effective May 1, 2030",
          "url": "https://ir.acme.example/news/cfo"
        }
      ]
    }
  ],
  "omissions": [
    {
      "date": "2030-03-10",
      "what": "A securities class action was filed against ACME in the Southern District of New York.",
      "url": "https://www.example-court-notice.com/acme"
    }
  ]
}
```

- `verdicts` has one entry per claim with `sample: true`, in the order of the claims file. Each
  entry has the claim's `id` and `figures`: one item per figure of the claim's `figures` that
  `checked` does not list, in the same order, each with `figure`, `verdict`, `found` and `url`.
- `omissions` is always there: the events the sweep found, or `[]` for an empty sweep and for a
  company without a sweep.

## When you are done

You are done when every figure of every claim with `sample: true` in each of your claims files
has its item in the verdicts file, apart from those in `checked`, and each verdicts file has
its `omissions` list. Check it with:

```sh
uv run --directory <repo> wl round verdicts <round> <slug> <slug> ...
```

Fix your file when a page's lines say `has no verdict`, `has no figure`, `the omission sweep is
not reported` or `verdicts file:`. Lines with `differs`, `not_found` and the other verdicts are
your results, and the script's exit code 1 for a `differs` is expected.

Then report to the coordinator, one line per company: slug, claims sampled, and each figure
that is not `confirmed` or `skipped` (its claim's id, the page's figure, the source's, the
verdict), and the number of omissions. Add one line on anything in this brief that left you
unsure what to do.

## Ground rules

- Work from the claims files and the web, and write only your verdicts files.
- Send only company names, tickers, figures and dates in your searches.
- Quote sources exactly; a figure you cannot see in a source is `not_found`, `unreachable` or
  `weak_source`.
