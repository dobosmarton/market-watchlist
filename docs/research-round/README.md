# Research rounds

A research round brings the company pages, the research notes and the score's readings up to
date, checks every new figure against its source, and publishes the result. Agents do the
research; the `wl round` commands choose what they work on, hand them the data and judge what
they wrote. This guide is for the coordinator, the Claude session that runs the round.

## What is where

The code and the briefs are here. The pages and everything a round writes are private and live
in the workspace, the folder `WL_WORKSPACE_DIR` names (by default the one above this checkout):

| In the workspace | What |
| --- | --- |
| `README.md` | the owner's guide: research rules, a table of the companies, the cross-company read of each round |
| `companies/<slug>.md` | the research pages; `companies/retired/` holds those of companies that left the list |
| `event_notes/<slug>.yaml` | per dated event, why it matters and what we look for |
| `bear_cases/` | the reviews that argue against a verdict that moved |
| `rounds/<date>/` | one folder per round (below) |
| `source_classes.yaml` | hosts the owner classed, added to `src/wl/rounds/source_classes.yaml` |
| `notion_manifest.json` | the addresses of the Notion pages |
| `dashboard/` | `glossary.html`, the glossary's entries about particular companies, and `published.json`, what the live dashboard holds |

Research notes, industry files, candidates, the list and the trades are in the folder
`WL_PRIVATE_DIR` names (by default this checkout), as in the repository's README. The briefs call
that folder `<private>`, this checkout `<repo>` and the workspace `<workspace>`.

`wl round start` creates `rounds/<date>/`, and each step writes its files there for the later
steps and the next round:

| Path | What | Written in |
| --- | --- | --- |
| `backup/` | the pages, notes, industry files and lists as they were at the start | step 2 |
| `scope.json` | the companies the round reviews in full (`full`) and the untouched ones (`skip`) | step 3 |
| `briefs/` | one data brief per `full` company | step 4 |
| `checked.json` | each time `wl round check` passed | step 6 |
| `dash/` | the dashboard's data files and their `manifest.json` | step 6 |
| `claims/` | each updated page's claims | step 7 |
| `verdicts/` | the verifiers' verdicts | step 8 |
| `notion/` | the pages for Notion and their `manifest.json` | step 12 |
| `publish/` | the plan and the documents of a dashboard publish | step 13 |

`wl round status <date>` shows how far a round is; without a date it lists every round. No
command deletes a round folder: old ones go when the owner says so.

## A round, step by step

`<date>` is the round's date (YYYY-MM-DD). Run every command in this checkout, with `uv run`
in front. The briefs are in [`briefs/`](briefs/); each begins with what the coordinator fills
in. Give agents absolute paths.

1. **Refresh the data**: `wl refresh`, outside the scheduled refresh. It passed when its last
   line ends in `0 failed`.
2. **Start the round**: `wl round start <date>`. It refuses a date that has a folder: carry on
   with that one, whose backups are the older pages. Then run `wl round check <date>` once.
   Nothing has changed yet, so a `fail` now comes from before the round: fix it first. A `fail`
   on `industries` names the files to handle in step 5: a peer without report figures gets them
   with [`peer-check.md`](briefs/peer-check.md), a stale reading is assessed again with
   [`industry.md`](briefs/industry.md), step 3.
3. **Scope it**: `wl round scope <date>`. A company is `full` when something happened since its
   own previous review:

   | Trigger | When |
   | --- | --- |
   | `held` | the owner holds it |
   | `reported` | it reported results |
   | `results` | a quarter's EPS was 5% or more off the consensus |
   | `check_due` | a check fell due, on its own day or with the results it waits for |
   | `event` | a confirmed event of our notes took place |
   | `trial` | the registry changed a trial's status, completion or results |
   | `filing` | a filing that is not routine |
   | `insiders` | an insider cluster or sale |
   | `consensus` | this year's consensus moved 5% or more in a month |
   | `shorts` | the shares sold short jumped 25% or more |
   | `move` | the price moved beyond both 5% and twice its usual spread |
   | `series` | a sector series of its industry moved 15% or more in a month |
   | `verdict` | its verdict moved and waits for a bear case |
   | `stale` | its last review is more than 45 days old |

   Every other company is `skip`: no new section, no review, no Notion push. To review one
   anyway, set its `tier` to `full` in `scope.json`. `wl round scope-brief <date>` prints the
   section "Where to spend the time" of the round brief; its part "Coordinator only" lists the
   untouched companies with their moves and dates, for you to weigh.

   Each company with the `verdict` trigger now gets one agent with
   [`bear-case.md`](briefs/bear-case.md). Let them finish before step 4: they add checks to the
   research files that the next agents extend. An `artefact` goes to the owner before the round
   continues. Then `wl refresh research` clears their `challenge_due` signals.

   A verdict moved by our data, our rules or the company's peers asks for no bear case. Look
   over the ones since the last round yourself, and fix one that looks wrong at its cause:
   `SELECT slug, as_of, before_verdict, verdict, causes FROM verdict_changes WHERE NOT
   review_wanted AND as_of > '<last round>'` with the `query` tool.
4. **Write the data briefs**: `wl round data-briefs <date>`. Each starts from its company's own
   previous review.
5. **Research**: agents with [`round.md`](briefs/round.md), for the `full` companies only. They
   edit the company's page, research file and event notes. You edit the workspace's `README.md`:
   the round's cross-company read says "<n> of <all> reviewed in full" and names the untouched
   companies in one line. Industry files flagged in step 2 go to agents in the same pass.
6. **Check it**: `wl refresh research` (after industry files changed also `wl refresh
   industries` and `wl refresh peers`), then `wl round check <date>`. It passes when no line
   says `fail`:

   | Line | What passes |
   | --- | --- |
   | `research files` | every research file loads |
   | `pages` | every page that differs from its backup has its new section above its own previous update, with all parts, nothing else removed, whole tables, and an evidence-log row that agrees with the research file |
   | `open checks` | no open check's day passed before the round; it says how many have no date |
   | `selection` | every company has a page and an industry; every retired one a closed page in `companies/retired/` |
   | `industries` | every file has peers with report figures and fresh readings |
   | `verdicts` | the gate of step 9; `skip` until `verdicts/` has files |
   | `dashboard data` | the data files were built; it says how many changed since the last round |
   | `private names` | no private company's name in this checkout's uncommitted changes |

   Send each fail to the agent that wrote the file, and check again. `wl round pages <date>`
   shows every page's line. One that ends in `grounds=event` passes, but its view moved on an
   event no check foresaw: name those companies and events in the cross-company read.
   `wl round intros` checks that every page kept its introduction.

   A review that marks an `exit` gets a second opinion now: a fresh agent with
   [`second-opinion.md`](briefs/second-opinion.md), case `exit`. Reload the research files after.
7. **Extract the claims**: `wl round claims <date>`. It checks the snapshot closes against the
   store itself.
8. **Verify**: fresh agents that wrote no page in this round, with
   [`verify.md`](briefs/verify.md), about ten companies each.
9. **Gate**: `wl round verdicts <date>` exits 1 while a sampled figure has no verdict, a claim
   differs from its source, or a verifier's file is incomplete. Once it passes, run
   `wl round check <date>` again.
10. **Fix and verify again** until step 9 passes. The page's author corrects the page and the
    research file: a figure that differs takes the source's, an `uncited` one the link the
    verifier found, one without a source becomes "not verified" or goes, an omission becomes a
    dated news bullet, and a check judged on a weak source gets a primary one or opens again.
    Rerun step 7, which drops the verdicts of claims whose text changed, and give those to a
    verifier. At the end add to the cross-company read:
    `Verified: <n> claims sampled, <n> corrected, <n> left as not verified.`
11. **Renew the watchlist** (below).
12. **Sync Notion**: `wl round notion <date>` writes the pages and names those that changed since
    the last push. Give only those to agents with [`notion.md`](briefs/notion.md).
13. **Publish the dashboard** (below).

## Renewing the watchlist

The rules are in the repository's README, "A list that renews itself". While `selection.yaml`
says `enabled: false`, do 1 to 3 and report the plan. A held company never leaves by itself.

1. `wl refresh candidates`. The rows of the MCP tool `candidates` marked `shortlisted` get a
   first look, at most five a round. Find out for each whether the owner's broker offers it
   (read only), then start one agent per company with [`first-look.md`](briefs/first-look.md).
   Where you cannot find out, `buyable` is `unknown` and a `promote` waits: ask the owner. Ask
   the same about every company marked `buyable: false`; for one that is offered now run
   `wl buyable <slug>` and put it at the top of the report.
2. Each `promote` gets a fresh agent with [`second-opinion.md`](briefs/second-opinion.md), case
   `promote`. Then `wl refresh candidates` again.
3. `wl select` prints who would join and leave, by which rule. A line the looks do not explain
   is a bug: stop and tell the owner.
4. `wl select --apply` carries it out, once a round.
5. `wl round retire-pages` moves the pages and event notes of the companies that left, closes
   them, and moves their rows in the workspace's `README.md`; a company that came back returns
   the same way. Leave a retired slug in its industry file: the track record compares it there.
6. For each company that joined: move it from `peers:` to `companies:` in its industry file (at
   least three usable peers stay), `wl refresh industries` and `wl refresh peers`, then its first
   page with [`first-review.md`](briefs/first-review.md), its introduction, steps 7 to 10 for its
   figures, and its Notion page with the address in `notion_manifest.json`. A returning company
   has all of these and gets a normal review.
7. Add `## Watchlist change: <date>` to the workspace's `README.md`: who joined and left, by
   which rule and why, and the central question of each new company.
8. `wl refresh research`, then `wl round check <date>`.

Report to the owner: companies that can be bought now, who joined or left and why, what waits,
and the looks that ended in `watch` or `drop`.

## Company introductions

A page opens with a plain introduction and a line of key facts. Writer agents follow
[`introduction.md`](briefs/introduction.md) and leave one JSON file per company with a source
for every fact; fresh agents verify them by the same brief; `wl round apply-intros <folder>`
writes them into the pages, with the listing from the watchlist and the revenue from the store.
Rounds leave introductions alone. After the annual reports, update the headcounts in the last
folder and apply it again.

[`adjustments.md`](briefs/adjustments.md) is a job of its own too: it types the one-off gains
that no filing tags.

## The dashboard

The page is eight files in `ui/dashboard/`, and its data are the files `wl round check` leaves in
`dash/`. Both live in the store of an artifact, which only Claude's tools can write, so
`wl round dashboard` does everything around those calls and stops with a reason when a step is
not safe. Publish after the round's last passing check:

1. Save the artifact's `datasets` and `files` collections (`db_list` with `as_file: true`), then
   `wl round dashboard prepare <date> --datasets <list> --files <list>`. It stops when the
   dashboard is not as last published, because someone edited it online: copy the edit into
   `ui/dashboard/`, then `wl round dashboard adopt`.
2. Make every `upload_asset` call it prints and save the answers.
3. `wl round dashboard writes <date> --answers <file>` prints one `db_write_files` call. Make it
   whole, so the page is never half new. `--answers` also reads a session's transcript.
4. Save both collections again and run `wl round dashboard verify <date> --datasets <list>
   --files <list>`. The publish is done when it prints `published and verified`.

`wl round dashboard build <date>` builds the data alone, and prints the events without a note
and the notes without an event.

### Changing the page

- Each script has a scope of its own; what two share goes on `window.WRL` (`common.js`). A new
  tab gets a script of its own. A file may be at most 256 KiB.
- A row's nested value reaches the page as JSON text: read it through `listOf`.
- A round reviews only some companies, so never assume that all were reviewed on its date.
- Read a company's buy and sell lines from its own row of `scores`, and the usual line through
  `usualLine`. Two texts repeat limits by hand: the glossary's "Decision score", and the caption
  of "What the latest results changed" (the `limits` of `signals.sql`).
- Terms in the glossary are explained wherever they appear (`data-also` lists other spellings).
  Entries about a particular company belong in the workspace's `dashboard/glossary.html`, which
  takes the place of `<!-- glossary -->`.
- The breakdown reads the five bold labels of a page's newest update; the build stops when one
  is missing.

## Before a commit

This repository is public and the watchlist is not. `wl round names` looks for the names, tickers
and slugs of the owner's companies in the uncommitted changes. A word that the last commit
already holds is not a hit; an ordinary word that happens to be a name can be, so read each one.
