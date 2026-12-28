# Brief: a plain introduction and key facts for a company

Each company page (`companies/<slug>.md`) opens with `## Business and market question`: a
short introduction to the company, a key-facts line, then the thesis. This brief says how to
write the introduction and the facts behind the line, and how a second agent verifies them.
`wl round apply-intros` puts them on the page; nobody edits the page by hand.

Today is the date the coordinator gives you. All paths are under `<workspace>`, the folder with
the pages, whose absolute path the coordinator gives you too.

## What you write: one JSON file per company

`rounds/<round>/intros/<slug>.json`, and nothing else (no page, no research file, no
Notion, no `wl refresh`):

```json
{
  "slug": "acme",
  "intro": "Acme makes industrial pumps and valves for water utilities, chemical plants and building owners in Europe and North America. ...",
  "headquarters": "Rotterdam, Netherlands",
  "founded": "1921",
  "employees": 14500,
  "employees_year": 2025,
  "sources": [
    {"claim": "Headquarters in Rotterdam", "url": "https://...", "quote": "registered office in Rotterdam"},
    {"claim": "About 14,500 employees at the end of 2025", "url": "https://...", "quote": "14,512 employees (FTE) at 31 December 2025"},
    {"claim": "Water utilities are about 40% of revenue", "url": "https://...", "quote": "..."}
  ]
}
```

- `founded` is a short string: the year, and for a spin-off or a renamed company the year
  of the company as it now is plus a few words, such as `"2026 (separated from Parentco)"`.
- `employees` is the latest year-end headcount the company reports (rounded on the page to
  about 3 significant figures), `employees_year` the year of that count. Full-time
  equivalents are fine when that is all the company gives. When a purchase, a sale or the
  company's own definition makes the reported count misstate its size today, you may work
  one out (reported count less a business sold, plus a business bought, less contingent
  staff): say how in the source's `claim` and add `"employees_note"`, a few words shown on
  the page beside the year, such as `"without Euro-Co"` or `"with Widget AG"`.
- Listing and revenue are not yours to write: the script takes them from the store.
- `sources` has one entry for the headquarters, the founding year, the headcount, and for
  every number and segment share in the introduction. `quote` is a short exact passage from
  the source (under 30 words) that a verifier can find with a text search.

## The introduction

3 to 5 sentences, 60 to 120 words, in everyday language, for a reader who has never heard
of the company. It answers, in this order:

1. What the company makes or does, and for whom (its customers), in concrete words: the
   products, not the category ("pumps and valves for water utilities", not "fluid technology
   solutions").
2. Where it operates and sells.
3. How it earns money: its main businesses or segments and their rough share of revenue
   ("about two thirds of revenue comes from ..."). A company that sells one product says
   what it sells, at what stage of launch, and who pays (insurers, partners, governments).
4. For a company without product sales (a drug developer, a developer of a new machine): what it is
   developing, for which patients or customers, and how far along it is (trial phase,
   licence step), plus who pays its bills meanwhile (partners, grants, cash raised).
5. Where it helps the reader: one recent change that shapes what the company is today (a
   spin-off, a merger, a rename, a business sold), with its month and year.

Rules:

- Explain every technical term in a few words the first time ("a heat exchanger, a device that
  passes heat from one liquid to another"). Spell out every abbreviation on first use, or avoid
  it. Write "US", not "U.S.", and avoid "Inc." and other dotted abbreviations (the checker
  counts sentences by their full stops).
- Facts only: no opinion, no thesis, no valuation, no share price, no forecast, no analyst
  views. Nothing about our scores or our view.
- No em dashes (—), no semicolons where a full stop works. None of these words: notably,
  robust, delve, "it's worth noting", "key takeaway". No sales language ("leading",
  "innovative", "world-class") unless you quote a measurable rank with a source ("the
  world's largest maker of water pumps by sales" needs a source).
- Use the company's own latest annual report (10-K, 20-F, 40-F or annual report) first,
  then its own website and investor pages. News articles only for a change the company's
  own documents do not yet cover, and say so in that source's `claim`.
- Read the company's current page first (`companies/<slug>.md`), especially its newest
  `## Research update`, so the introduction reflects the company as it is today
  (renames, acquisitions, spin-offs, launches). The page's existing introduction may be
  wrong or out of date: check it, do not copy it.
- Never invent a figure. When you cannot find one, leave the field `null` and say why in a
  `"missing"` key; the line then says `not reported` for that fact.

## Verifying (for the verifier agents)

You check files you did not write. For each `intros/<slug>.json`:

1. Open every `url` in `sources` and look for its `quote`. Mark the source `ok` when the
   quote is there and supports the `claim`, `differs` when the source says something else
   (give what it says), `not_found` when the quote or the page cannot be found.
2. Check each fact field against its source: `headquarters`, `founded`, `employees` and
   `employees_year`. A headcount within 2% of the source's figure, or the right figure for a
   different date than `employees_year`, is `differs`.
3. Read the `intro` sentence by sentence. Every statement must be supported by a source in
   the file or by the company's own annual report or website (find it). Flag any statement
   that is wrong, out of date today, unsupported, an opinion or sales language,
   or a term left unexplained.

Write `rounds/<round>/verdicts/<slug>.json`:

```json
{
  "slug": "acme",
  "sources": [{"claim": "...", "verdict": "ok", "note": ""}],
  "fields": {"headquarters": "ok", "founded": "ok", "employees": "differs: 14,512 at 31 Dec 2025 is right; file says 2024"},
  "intro": [{"text": "the sentence or phrase", "verdict": "differs", "note": "what the source says, with its URL"}]
}
```

`intro` lists only the statements you flag; an empty list means every statement holds.
Edit no `intros/` file yourself.
