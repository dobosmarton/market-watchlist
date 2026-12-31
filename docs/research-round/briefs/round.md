# Brief: update the research pages of a round

> Coordinator: fill in `<round>` (the round date, YYYY-MM-DD), `<workspace>` (the folder with the
> pages), `<repo>` (this checkout) and `<private>` (its private files) as absolute paths before you send this. Replace
> "Where to spend the time" with the part of `wl round scope-brief <round>` above
> "Coordinator only", and add what only a person knows.

You are updating company research pages in a personal Markdown research workspace:
`<workspace>/companies/<slug>.md`, and each company's
research notes file (step 5). Today is `<round>`. Your company's previous update
is the newest `## Research update:` section on its page; companies in one round can come from
updates of different dates, so read its date from your data brief: the line "Close on <date>
(the close the <previous update> update used)" gives that update's date, the close it used and
the change since. The snapshot close is the one the data brief names. Read `<workspace>/README.md`
(research rules and the latest cross-company read) and your company pages in full before
writing. Copy the structure of the page's newest update exactly (a first review's update has
the same parts; its interpretation opens with "Initial view: open.", which yours does not
repeat).

For each company you also get a data brief from the owner's own price pipeline (watchlist-data):
`<workspace>/rounds/<round>/briefs/<slug>.md`.
It has the snapshot close with venue and data source, the date of your company's previous
update and the close it used, the change since that close, the daily closes after it, the
52-week range, returns, market cap and ratios, and "signals": price events, SEC filings,
exchange announcements (Oslo NewsWeb, Nasdaq Copenhagen), insider trades (SEC Form 4, BaFin),
results and dividend dates (calendar) and the owner's decision score. Use these numbers for the price snapshot and cite them as
"watchlist-data (<source> daily close, <venue>)". Ratios there are computed from filed
financials and can lag; label their basis if you use them. The decision score lines are the
owner's own screen: do not quote them in the page. Do not query any other local database; the
brief has what you need.

Where the store has them, the brief also gives:

- Yahoo's consensus for this and the next fiscal year, the last quarter's EPS against its
  estimate, and the short interest (US listings). These are Yahoo's figures, not filed facts
  and not part of the score: cite them as "watchlist-data (Yahoo consensus, <date>)" or
  "watchlist-data (Yahoo short interest, settled <date>)", and judge no check on them;
- `## Trials`: the company's running trials and those the registry changed since your
  company's previous update, each with its ClinicalTrials.gov link, which is a primary source
  (a trial registry) for its status and dates;
- `## Sector series`: the commodity or freight series of the company's industry, with the last
  close and its 1-, 3- and 12-month changes. Quote these figures with their date, never a price
  from memory, and say so when a series is a proxy (a fund standing in for a price).

The signals list the changes among them: results beats and misses, consensus revisions, jumps
in short interest, trial changes and series moves.

## What to change in each page

1. Header line: set `**As of:**` to <round>. If you reviewed newly published results, update
   `**Research status:**` (e.g. "Q3 reviewed"). Keep the theme.
2. Insert a new section `## Research update: <round>` directly ABOVE the previous update
   (newest first). Same parts, same bold labels, same order:
   - `**Latest period reviewed:** ... · **Primary source:** [title (date)](url)`. If the company has
     not reported since the previous update, say the latest period is unchanged and give the
     scheduled date of the next report, with a source.
   - `**Reported evidence**`: for a new period, the figures against the prior year and against
     guidance or consensus where a source gives it; guidance changes; segment detail the page's
     "Signals to track" asks for. For a trial readout or a scientific meeting, the endpoints and
     figures the company reported against the thresholds in its open checks. Answer the previous
     update's "What to check next" items one by one where the new disclosure allows; say plainly
     when it does not. Without a new period or readout, keep this short (one or two bullets).
   - `**News since last update**`: dated bullets from the date of your company's previous
     update (in the data brief) to <round> (contracts,
     guidance, capital actions, management, regulation, analyst rating/target changes with the
     broker named). Do not repeat items the previous update already has. Include notable insider
     trades or 5%-holder filings from the data brief. If you find nothing, say so in one bullet.
   - `**Price and market snapshot**`: the snapshot close from the data brief and the change
     since the close your previous update used, position in the 52-week range, and the reaction
     to results or data if the company reported.
   - `**Interpretation (inference)**`: one paragraph. Say whether the thesis strengthened,
     weakened, turned mixed or stayed unchanged versus the previous update, and why, tied to the
     evidence. Short if nothing happened. If the data brief has a `HELD` line, the owner holds
     the company: add one sentence on whether this round changes the case for holding it
     (evidence only; the pages give no buy or sell advice, and never state the position's size).
   - `**What to check next**`: the next report date and the specific items to check.
3. `### Metric history` table: append rows for each newly reported key figure, and one row for
   the snapshot share price close (from the data brief). Keep the existing columns and notes.
4. `## Evidence and decision log`: append one row dated <round> in the existing format.
   Start the "Effect on assessment" cell with the same word you use in step 5 (Strengthened,
   Weakened, Mixed or Unchanged).
5. The research notes file
   `<private>/research/<slug>.yaml`
   (its format is explained in `research.example/acme.yaml` in the same folder). Edit it in
   place and keep its layout:
   - append one review dated <round> at the end of `reviews`: `change` is what this round
     did to the thesis, and it becomes the company's view (the view is the latest review that
     is not `unchanged`, read against the first review). Use `unchanged` when the evidence does
     not move the thesis; when it does, use the word that should describe the thesis from now
     on: `strengthened`, `weakened` or `mixed`, and give the review its `grounds` (below). Add
     `period` if you reviewed a new reporting period, a one- or two-sentence `note` with the
     verdict and its main reason, and `source_url` (the primary source);
   - judge every open check the new evidence answers, above all those due on or before
     <round>: set `status` (passed, partly, failed, or dropped if it no longer matters),
     `result` (what the evidence showed, with the figure) and `judged: <round>`. Leave checks
     the evidence does not answer open, but give one whose day has passed a new one: the next
     period's `results_for` when its report came without an answer, or the next `due`. An open
     check past its day shows on the dashboard as overdue, and the round does not pass. If the
     report itself has not come yet, look up its day and put it in `events` with
     `confirmed: true` once the company announced it;
   - add new checks from your "What to check next": an `id` of lower-case words and dashes,
     unique in the file; `added: <round>`, the day the check was written; a testable
     `question` with its threshold; and what answers it, one of three:
     - `results_for: <last day of the period>` when a report answers it, such as `2029-12-31`
       for Q4 2029 results. The report's own day comes from the calendar and moves with it, so
       never type that day as `due`. A question a 10-K or annual report answers counts too;
     - `due: <day>` for any other day: one the company announced (a capital markets day, a
       regulator's decision), or the last day the question or the company's guidance gives
       ("by the end of March");
     - neither, when nobody can date it (a court case, an offer). Then say in "What to check
       next" what news you wait for;
   - a review that moves the view (`strengthened`, `weakened` or `mixed`) names its `grounds`:
     checks, an event, or both. A review that is `unchanged` has no `grounds` key.
     - `checks`: the ids of checks judged since your company's previous review (in practice
       the ones you judged in this round), each `passed`, `partly` or `failed`, and each with
       an `added` date earlier than its `judged` date. A check written and judged on the same
       day foresaw nothing, so a check you add today is no ground today. Name each id once. A
       `strengthened` review cites no `failed` check, a `weakened` review no `passed` check; a
       `mixed` review may cite any.
     - `event`: a named event no check foresaw, on one line of at most 120 characters (such
       as `Order guide cut`). The review's `source_url` is its source, so the review needs one.

     When nothing qualifies, the review is `unchanged`, whatever the note argues. A moving
     review, with its items indented as the file's other reviews are:

     ```yaml
     - date: 2030-03-15
       change: weakened
       period: Q4 2029
       note: Orders fell again (-6%) and the order guide was cut; margin and cash held.
       source_url: https://example.com/acme/q4-2029
       grounds:
         checks: [q4-orders]
         event: Order guide cut
     ```

   - mark an `exit` on the review only when something drastic took away the reason to follow the
     company: `kind` is `takeover` (agreed, not rumoured), `delisting`, `insolvency`,
     `thesis_broken` (what has to be true can no longer come true) or `industry_broken`, and
     `note` says in one sentence what changed. The review moves the view (usually `weakened`)
     and rests on an event or a failed check. The company then leaves the watchlist by itself
     once a second agent agrees, so leave `second` out. A high price, a low score, one weak
     quarter or a delay is no exit. Indented under the review:

     ```yaml
       exit:
         kind: takeover
         note: Shareholders accepted the cash offer of EUR 40 a share; delisting follows in March.
     ```

   - add or correct `events` dated after `<round>` (`confirmed: true` only for a date the
     company announced, with its `source_url`); keep past events, they record when the company
     reported. Do not remove past reviews or judged checks, and leave `challenges` as they are
     (a bear-case reviewer writes them, with a few open checks you treat like any other).
   - Keep the thesis unless the evidence changed what has to be true; if you change it, say so
     in the review's note.
   - Check the file still loads:
     `uv run --directory <repo> python -c "from pathlib import Path; from wl.sources.research import parse_note; parse_note('<slug>', Path('<private>/research/<slug>.yaml')); print('ok')"`
     and fix anything it reports. It names the review or check that breaks a rule above
     (grounds, `added`).
6. The event notes file `<workspace>/event_notes/<slug>.yaml`
   (the dashboard's calendar shows it; the header of the file explains the format). For every
   event in the research file dated from tomorrow on, and for the next results date even when it
   is only Yahoo's estimate, keep one entry with the same `date` and `kind`:
   - `why`: how and why the event affects this company, in one or two plain sentences a reader
     without a finance background can follow (say what the thing is before saying why it matters);
   - `watch`: what we are looking for, with the thresholds from the open checks.
   Add entries for new events, move an entry when its date moved, rewrite it when the round
   changed what matters, and delete entries dated before today.
7. Leave everything else as it is, the introduction and its `**Key facts:**` line included
   (`wl round apply-intros` writes them; when a new annual report gives a new headcount, change
   only that number in the line). Edit only your assigned pages, their research files and their
   event notes files. Do not edit README.md (the coordinator does). Do not touch Notion or any
   other file. Do not run `wl refresh` and do not commit anything.

## Research and sourcing rules

- Use web search, and the web-fetch agent or tool to read pages. Prefer primary sources: company
  IR releases and reports, exchange notices (Oslo NewsWeb, Nasdaq Copenhagen, EQS/DGAP, Euronext),
  SEC filings, scientific meeting abstracts. Link every material fact to a dated source.
  Secondary press is fine for analyst actions and price reactions; say so, and flag AI-assisted
  or unverifiable sources the way the existing pages do.
- Never invent a figure. If you cannot verify something, write "not verified" or leave it out.
- Put each figure in the same bullet as the link to its source: a verifier checks the figures
  of each bullet against that bullet's links only (a Reported evidence bullet without a link
  against the update's Primary source).
- A check you judge rests on a primary source: the company's own release or report, a filing,
  an exchange notice, a regulator, a trial registry or a meeting abstract. Give that source as
  the review's `source_url`. A check that only a summary, transcript or press article answers
  stays open.
- For a company with a filing under EU review (a marketing authorisation application at the
  EMA), read that month's CHMP meeting agenda and highlights on ema.europa.eu. FDA decision
  dates and CHMP agendas have no data feed, so type each such date under `events:` in the
  research file (`kind: event`; `confirmed: true` with its `source_url` when the company or
  the agency announced it).
- Separate reported facts, management guidance and your own inference, as the pages already do.
- Keep money in the reporting currency and prices in the quote currency of the listing in the
  data brief. Analyst targets and ratings are opinions; attribute them.
- Do not send the owner's email or any personal detail in requests.

## Style

- Match the existing pages: plain, specific, short sentences, numbers with units and dates.
- Do not use em dashes (—) in anything you write. Use commas, colons, parentheses or full stops.
  En dashes in numeric ranges and the minus sign are fine. Leave existing em dashes alone.
- No filler or hype ("notably", "robust", "delve", "it's worth noting", "key takeaway").

## What to return to the coordinator

For each company, at most 6 lines: slug; status line you set; thesis direction versus the
previous update (strengthened / weakened / unchanged / mixed) and the reason in one sentence,
with the review's grounds when it moved (the check ids, or `event: <the event>`); the 2-3
headline figures you recorded with the period; the checks you judged (id: status); the next
results date (and source); anything unverified.

## Where to spend the time

(The coordinator puts the scope's section here: which companies this round reviews in full, and
for each one the triggers that say why.)
