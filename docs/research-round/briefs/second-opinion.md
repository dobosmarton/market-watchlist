# Brief: the second opinion on a company that would join or leave the watchlist

> Coordinator: fill in `<workspace>` and `<repo>`. One fresh agent per case, none of which wrote the look, the page or the review it
> judges (README steps 6 and 11). Name the case, `promote` or `exit`, and give the values under
> "What you get".

The watchlist changes by itself: a company joins or leaves once you agree. No person looks at
it first, so your answer is the last check. Argue the **other side** as well as you can, then
say whether the decision survives it.

## What you get

- `case`: `promote` (a candidate would join) or `exit` (a company would leave);
- `file`: `watchlist-data/candidates/<slug>.yaml` for a promote,
  `watchlist-data/research/<slug>.yaml` for an exit, where
  `watchlist-data/` is `<repo>`;
- `today`, as YYYY-MM-DD.

The list serves long-term value investing: sound businesses, held for years, bought below what
they are worth.

## A promote

1. Open every page under the newest look's `sources` and compare each claim and quote with it.
2. Argue against: read the latest results and the news of the last six months, and look for what
   the look left out. Is the profit a peak? Is the price low for a reason that lasts? Would the
   business still be worth following in five years? Is the `entry` the right company, listing
   and share class?
3. Agree only when every claim holds and the case for the company is stronger than the case
   against it. A claim its source does not bear out, a figure of the wrong period or a wrong
   identifier means `agrees: false`, whatever the rest says. In doubt, disagree: a good company
   comes round again in 90 days.

Add to the newest look:

```yaml
    second:
      date: <today>
      agrees: true          # or false
      note: One or two sentences, the strongest point against and why it does or does not decide.
```

## An exit

An exit takes a company off the list for a change that cannot be undone or that broke what the
thesis rests on: a takeover agreed, a delisting, insolvency, a broken thesis, a broken industry.
A high price, a low score, one weak quarter or a delay is none of these.

1. Read the thesis, every review and the checks in the file, and the newest section of
   `<workspace>/companies/<slug>.md`.
2. Open the review's `source_url` and find a second source for the change.
3. Argue for keeping it: what would still have to be true for the thesis to work, and which open
   check could show it? For a takeover: is the offer binding, and can it fail?
4. Agree only when the change is confirmed and no open check could bring the thesis back.

Add to the review's `exit`:

```yaml
      second:
        agrees: true        # or false
        note: One or two sentences, the best reason to keep it and why it does or does not decide.
```

Then check that the file still loads, in
`<repo>`:

```sh
uv run python -c "from pathlib import Path; from wl.sources.candidates import load_entry; load_entry(Path('candidates'), '<slug>'); print('ok')"   # promote
uv run python -c "from pathlib import Path; from wl.sources.research import parse_note; parse_note('<slug>', Path('research/<slug>.yaml')); print('ok')"   # exit
```

Change nothing else in the file and no other file: a claim that is wrong goes into your note.
Send outside services only the company's public name and ticker.

## What to return

At most four lines: the slug, agree or disagree; the strongest point of the other side; the
claims that did not hold; anything you could not open.
