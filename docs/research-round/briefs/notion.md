# Brief: push prepared research pages to Notion

> Coordinator: fill in `<round>` and `<workspace>`. Assign the pages `wl round notion <round>`
> names (`guide` is the workspace's README) and no others, each with its page id from
> `<workspace>/notion_manifest.json`, and mark each company page "set As of". A page off the list
> is the same in Notion as here, so it gets no push and keeps its As of date.

Push only the pages assigned to you, and set "As of" on those alone.

Files are in
`<workspace>/rounds/<round>/notion/<slug>.md`. They are
already converted to Notion-flavored Markdown (dollar signs are escaped as \$ so Notion does not
read them as inline math). Do not edit, summarise, shorten or reformat them.

First load the Notion tools with ToolSearch:
"select:mcp__claude_ai_Notion__notion-update-page,mcp__claude_ai_Notion__notion-fetch".

For each assigned page, in order:
1. Read the file in full with the Read tool (it can be 30 KB; read all of it).
2. Call notion-update-page with command "replace_content", page_id as given, allow_async false,
   and new_str = the file's exact text (strip the Read tool's line-number prefixes; keep every
   line, blank line, table row and backslash).
3. For pages marked "set As of", call notion-update-page with command "update_properties" and
   properties {"date:As of:start": "<round>", "date:As of:is_datetime": 0}.

After the first page whose file contains "\$", fetch that page once with notion-fetch and check
that dollar amounts (e.g. "$3.3bn") appear as plain text, not as equations, and that its last
table (Evidence and decision log) is complete. If either is wrong, stop and report what you see.

If a call fails, retry once; if it fails again, report the error and move on. Change nothing
else in Notion: no other pages, properties, databases or comments.

Report back one line per page: slug, done or the error.
