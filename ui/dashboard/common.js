window.WRL = (() => {
  const STANCE = {
    strengthened: { label: "Strengthened", glyph: "▲", color: "var(--color-ok)" },
    weakened: { label: "Weakened", glyph: "▼", color: "var(--color-bad)" },
    mixed: { label: "Mixed", glyph: "◆", color: "var(--color-warn)" },
    open: { label: "Open", glyph: "○", color: "var(--color-fg-muted)" },
  };
  const CHANGE = {
    strengthened: STANCE.strengthened,
    weakened: STANCE.weakened,
    mixed: STANCE.mixed,
    unchanged: { label: "Unchanged", glyph: "·", color: "var(--color-fg-muted)" },
    "first review": { label: "First review", glyph: "○", color: "var(--color-fg)" },
  };
  const ORDER = ["strengthened", "mixed", "weakened", "open"];
  const MOVED = ["strengthened", "weakened", "mixed"];
  const parse = d3.utcParse("%Y-%m-%d");
  const day = d3.utcFormat("%-d %b");
  const fullDay = d3.utcFormat("%-d %b %Y");
  const fmt = (v, digits = 1) => (v == null ? "—" : d3.format(`,.${digits}f`)(v));
  const price = (v) => fmt(v, v >= 1000 ? 0 : 2);
  const pct = (v) =>
    v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${d3.format(".1f")(Math.abs(v))}%`;
  const ok = (id) => dash.data(id).status === "ok";
  const rows = (id) => (ok(id) ? dash.data(id).data : []);
  const byKey = (id) => new Map(rows(id).map((r) => [r.slug, r]));
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const chip = (standing, label) =>
    el(
      "span",
      `wrl-chip wrl-v-${standing in STANCE ? standing : "open"}`,
      label ?? (STANCE[standing] ?? STANCE.open).label,
    );
  const link = (title, url) => {
    if (!url || !/^https?:\/\//.test(url)) return document.createTextNode(title || "—");
    const a = el("a", null, title || url);
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener";
    return a;
  };
  const priceMap = () => d3.group(rows("prices"), (p) => p.slug);
  const rounds = () => [...new Set(rows("research_log").map((r) => r.date))].sort();
  // a day with nothing but first reviews (companies that joined between rounds) is no round
  const latestRound = (log) =>
    log
      .filter((r) => r.change !== "first review")
      .map((r) => r.date)
      .sort()
      .at(-1) ??
    log
      .map((r) => r.date)
      .sort()
      .at(-1);
  const today = () => d3.utcDay.floor(new Date());
  const upcoming = (slug) =>
    rows("calendar").filter((e) => (!slug || e.slug === slug) && parse(e.date) >= today());
  const eventTitle = (e) => String(e.title).replace(" (date from Yahoo Finance)", "");
  const eventStatus = (e) =>
    e.confirmed
      ? "Confirmed by the company"
      : e.source === "yahoo"
        ? "Yahoo Finance estimate"
        : e.source === "clinicaltrials"
          ? "Trial registry estimate"
          : "Not confirmed";
  // the event the calendar shows: the one picked, else the next one ahead
  const event = () => rows("calendar").find((e) => e.key === state.event) ?? upcoming()[0] ?? null;
  const held = () => new Set(rows("positions").map((p) => p.slug));
  const money = (v, ccy) => (v == null ? "—" : `${fmt(v, 2)} ${ccy}`);
  const euro = (v) => (v == null ? "—" : `${v < 0 ? "−" : ""}€${fmt(Math.abs(v), 2)}`);
  const badge = () => el("span", "wrl-badge", "Held");
  // a glossary term written by a drawing, explained when pointed at like those in the HTML
  const term = (key, text = key) => {
    const span = el("span", "wrl-term", text);
    span.tabIndex = 0;
    span.dataset.term = key;
    return span;
  };
  // a text whose explanation is lines of the drawing's own, shown like a glossary term's
  const explained = (text, key, lines) => {
    const span = term(key, text);
    span.explained = { key, lines };
    span.setAttribute("role", "img");
    span.setAttribute("aria-label", `${text}: ${lines.join("; ")}`);
    return span;
  };
  // names the field of a company's row that a node shows
  const cite = (node, source, field, slug) => {
    node.dataset.source = source;
    node.dataset.field = field;
    node.dataset.where = `slug=${slug}`;
    return node;
  };
  // a line that opens with a glossary term, such as "Grounds: ..."
  const termLine = (key, rest, shown) => {
    const line = el("p", "wrl-why");
    const label = el("b");
    label.append(term(key), rest);
    line.append(label, shown);
    return line;
  };
  // what our view rests on: the view, since when, and the grounds the review that set it names
  const grounds = (co) => {
    if (!co?.view_grounds) return null;
    const view = (STANCE[co.view] ?? STANCE.open).label.toLowerCase();
    const text = `${view} since ${day(parse(co.view_since))}, on ${co.view_grounds}`;
    return termLine(
      "Grounds",
      ": ",
      cite(el("span", null, text), "companies", "view_grounds", co.slug),
    );
  };
  const capitalized = (text) => `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
  // the score's verdict as a chip that explains the score (from the glossary) when pointed at
  const verdictChip = (score) => {
    const chip = el(
      "span",
      `wrl-verdict wrl-verdict-${score?.verdict ?? "none"} wrl-term`,
      capitalized(score?.action ?? "no verdict yet"),
    );
    chip.tabIndex = 0;
    chip.dataset.term = "Decision score";
    return chip;
  };
  // since when the verdict is what it is and what changed it, or nothing if it never changed
  const verdictSince = (score) => {
    if (!score?.verdict_since) return null;
    const since = `${capitalized(score.verdict)} since ${day(parse(score.verdict_since))}`;
    // the review explains a change from before causes were recorded
    const unknown = score.review_date ? "" : "; the cause was not recorded";
    const cause = score.verdict_because ? `, because of ${score.verdict_because}` : unknown;
    const text = `${since} (${score.verdict_before} before)${cause}.`;
    return cite(el("p", "wrl-muted", text), "scores", "verdict_because", score.slug);
  };
  // the bear-case review of the verdict: its outcome and why, or nothing without one
  const verdictReview = (score) => {
    if (!score?.review_date) return null;
    const text = `${score.review_outcome}. ${score.review_note}`;
    return termLine(
      "Verdict review",
      `, ${day(parse(score.review_date))}: `,
      cite(el("span", null, text), "scores", "review_note", score.slug),
    );
  };
  const openChecks = (slug) =>
    rows("checks").filter((c) => c.status === "open" && (!slug || c.slug === slug));
  const openCount = (n) => `${n} open ${n === 1 ? "check" : "checks"}`;
  const overdue = (c) => Boolean(c.date) && parse(c.date) < today();
  // what answers a check, in words: "the results around 23 Feb 2027 (estimate)"
  const answer = (c) => {
    if (!c.date) return `the results for the period to ${fullDay(parse(c.results_for))}`;
    const when = fullDay(parse(c.date));
    if (c.answered_by === "day") return when;
    return c.estimated ? `the results around ${when} (estimate)` : `the results on ${when}`;
  };
  // when an open check is answered, as a line of its own
  const answerLine = (c) => {
    if (!c.answered_by) return "No date: waits for news";
    const line = `${c.answered_by === "day" ? "by" : "with"} ${answer(c)}`;
    if (overdue(c)) return `Overdue: was due ${line}`;
    return `${capitalized(line)}${c.date ? "" : ", no date yet"}`;
  };
  // the next day that answers open checks of a company, and how many of them it answers
  const nextAnswers = (slug) => {
    const open = openChecks(slug);
    if (!open.length) return null;
    const ahead = open.filter((c) => c.date && !overdue(c));
    const next = d3.least(ahead, (a, b) => d3.ascending(a.date, b.date));
    const answered = ahead.filter((c) => c.date === next?.date).length;
    const all = openCount(open.length);
    const text = next ? `${answer(next)}, for ${answered} of ${all}` : `no date yet for ${all}`;
    const late = open.filter(overdue).length;
    const shown = el("span", null, late ? `${text}; ${late} overdue` : text);
    shown.dataset.source = "checks";
    return termLine("Next answers", ": ", shown);
  };
  // what stands under a verdict: when and why it last changed, its review, and what comes next
  const verdictLines = (score) =>
    [verdictSince(score), verdictReview(score), nextAnswers(score?.slug)].filter(Boolean);
  const PARTS = [
    { key: "thesis", label: "Thesis" },
    { key: "quality", label: "Business quality" },
    { key: "progress", label: "Progress" },
    { key: "history", label: "Own history" },
    { key: "peers", label: "Industry peers" },
    { key: "strength", label: "Balance sheet" },
    { key: "funding", label: "Funding" },
    { key: "dilution", label: "Dilution" },
    { key: "long_term", label: "Long-term trend" },
    { key: "hype", label: "Hype cycle" },
  ];
  const METRIC = {
    ev_ebitda: "EV/EBITDA",
    ev_ebitda_cycle: "EV/EBITDA on 5-year average EBITDA",
    pe: "P/E",
    ev_sales: "EV/Sales",
    price_cash: "Price to net cash",
  };
  const RULESET = {
    established: "established",
    emerging: "emerging",
    pre_revenue: "pre-revenue",
    cash_burning: "cash-burning",
    early_stage: "early-stage",
  };
  const state = {
    company: null,
    event: null,
    range: "rounds",
    base: "prev",
    bench: "peers",
    mood: "established",
    selected: null,
  };
  const order = () => {
    const rank = (c) => ORDER.indexOf(c.view);
    return [...rows("companies")].sort(
      (a, b) => rank(a) - rank(b) || a.company.localeCompare(b.company),
    );
  };
  const current = () => {
    const list = order();
    return (
      list.find((c) => c.slug === state.company) ??
      list.find((c) => c.slug === rows("attention")[0]?.slug) ??
      list[0] ??
      null
    );
  };
  // a floating box inside a chart's own drawing
  const tip = (host) => {
    const box = el("div", "wrl-tip");
    host.append(box);
    return {
      show(lines, x, y) {
        box.replaceChildren(...lines.filter(Boolean).map((line) => el("div", null, line)));
        box.style.display = "block";
        box.style.left = `${Math.max(0, Math.min(x + 12, host.clientWidth - box.offsetWidth - 2))}px`;
        box.style.top = `${Math.max(0, y + 14)}px`;
      },
      hide() {
        box.style.display = "none";
      },
    };
  };
  const spark = (points, { w = 110, h = 34, split = null, label = "" } = {}) => {
    const svg = d3
      .create("svg")
      .attr("viewBox", `0 0 ${w} ${h}`)
      .attr("width", w)
      .attr("height", h)
      .attr("role", "img")
      .attr("aria-label", label);
    if (points.length < 2) return svg.node();
    const x = d3
      .scaleUtc()
      .domain(d3.extent(points, (p) => p.date))
      .range([2, w - 4]);
    const y = d3
      .scaleLinear()
      .domain(d3.extent(points, (p) => p.close))
      .range([h - 4, 4]);
    const line = d3
      .line()
      .x((p) => x(p.date))
      .y((p) => y(p.close));
    svg
      .append("path")
      .datum(points)
      .attr("d", line)
      .style("fill", "none")
      .style("stroke", "var(--cds-chart-muted)")
      .style("stroke-width", 1.5);
    const tail = split ? points.filter((p) => p.date >= split) : [];
    if (tail.length > 1) {
      const up = tail.at(-1).close >= tail[0].close;
      svg
        .append("path")
        .datum(tail)
        .attr("d", line)
        .style("fill", "none")
        .style("stroke", up ? "var(--color-ok)" : "var(--color-bad)")
        .style("stroke-width", 2);
    }
    const end = points.at(-1);
    svg
      .append("circle")
      .attr("cx", x(end.date))
      .attr("cy", y(end.close))
      .attr("r", 2.5)
      .style("fill", "var(--color-fg)");
    return svg.node();
  };
  return {
    STANCE,
    CHANGE,
    ORDER,
    MOVED,
    MOVE_FLAG: 5,
    HORIZON_WEEKS: 12,
    parse,
    day,
    fullDay,
    fmt,
    price,
    pct,
    ok,
    rows,
    byKey,
    el,
    chip,
    link,
    priceMap,
    rounds,
    latestRound,
    today,
    upcoming,
    eventTitle,
    eventStatus,
    event,
    held,
    money,
    euro,
    badge,
    term,
    explained,
    grounds,
    verdictChip,
    verdictLines,
    openChecks,
    openCount,
    answerLine,
    PARTS,
    METRIC,
    RULESET,
    state,
    order,
    current,
    tip,
    spark,
  };
})();

dash.calc("stance_now", {
  title: "Where each thesis stands now",
  description: "Each company's latest evidence-log row: its standing view and last change.",
  inputs: ["research_log"],
  fn: (log) => {
    const latest = new Map();
    for (const row of log) latest.set(row.slug, row);
    return [...latest.values()].map((r) => ({
      slug: r.slug,
      company: r.company,
      theme: r.theme,
      status_now: r.status_now,
      standing: r.standing,
      last_change: r.change,
      last_date: r.date,
    }));
  },
});

dash.calc("standing_counts", {
  title: "Companies by standing view",
  description: "How many companies stand at each view now.",
  inputs: ["stance_now"],
  fn: (stance) =>
    ["strengthened", "weakened", "mixed", "open"].map((standing) => ({
      standing,
      n: stance.filter((s) => s.standing === standing).length,
    })),
});

dash.calc("sector_stats", {
  title: "The watchlist by market sector",
  description:
    "Each sector's companies with their average score, views, industry outlook and price trend, and its share of the watchlist and of the candidates that pass the screen.",
  inputs: ["sectors", "company_health"],
  fn: (sectors, health) => {
    const all = d3.sum(sectors, (s) => s.companies);
    const passed = d3.sum(sectors, (s) => s.candidates);
    const share = (n, of) => (of ? (100 * n) / of : 0);
    const mean = (list, field) =>
      d3.mean(
        list.filter((c) => c[field] != null),
        (c) => c[field],
      ) ?? null;
    return sectors.map((s) => {
      const list = health.filter((c) => c.sector === s.sector);
      const count = (test) => list.filter(test).length;
      const trend = list.filter((c) => c.vs_sma200_pct != null);
      return {
        ...s,
        share_pct: share(s.companies, all),
        candidate_share_pct: share(s.candidates, passed),
        avg_score: mean(list, "score"),
        strengthened: count((c) => c.view === "strengthened"),
        mixed: count((c) => c.view === "mixed"),
        weakened: count((c) => c.view === "weakened"),
        open: count((c) => c.view === "open"),
        tailwind: count((c) => /tailwind/.test(c.long_term_level)),
        neutral: count((c) => c.long_term_level === "neutral"),
        headwind: count((c) => /headwind/.test(c.long_term_level)),
        above: trend.filter((c) => c.vs_sma200_pct > 0).length,
        with_trend: trend.length,
        return_3m_pct:
          d3.median(
            list.filter((c) => c.return_3m_pct != null),
            (c) => c.return_3m_pct,
          ) ?? null,
      };
    });
  },
});

dash.calc("hygiene", {
  title: "Is the watchlist in order",
  description:
    "How many companies need a look, per check: first our own work, then their place on the list.",
  inputs: ["company_health"],
  fn: (health) => {
    const REVIEW_DAYS = 90;
    const FULL_SCORE = 80; // per cent of the score's parts
    const PER_INDUSTRY = 3;
    const marketValue = (c) => /market cap/.test(c.missing ?? "");
    const newest = d3.max(health, (c) => c.price_date);
    const oldest = d3.utcFormat("%Y-%m-%d")(d3.utcDay.offset(new Date(), -REVIEW_DAYS));
    const industries = d3.rollup(
      health,
      (list) => list.length,
      (c) => c.industry_name,
    );
    const rules = [
      [
        "work",
        "reviewed",
        `Not reviewed for ${REVIEW_DAYS} days`,
        (c) => !c.last_review || c.last_review < oldest,
      ],
      [
        "work",
        "overdue",
        "A check whose date has passed without an answer",
        (c) => c.overdue_checks > 0,
      ],
      ["work", "price", "Closing price older than the others", (c) => c.price_date !== newest],
      [
        "work",
        "coverage",
        `Score built on less than ${FULL_SCORE}% of its parts`,
        (c) => (c.coverage_pct ?? 0) < FULL_SCORE,
      ],
      [
        "work",
        "market_value",
        "Market value far from Yahoo's, so the share count needs a look",
        marketValue,
      ],
      [
        "work",
        "accounts",
        "A figure we could not find in the filed accounts",
        (c) => c.missing && !marketValue(c),
      ],
      ["place", "weakened", "Our view has weakened", (c) => c.view === "weakened"],
      [
        "place",
        "headwind",
        "Its industry's outlook is poor",
        (c) => /headwind/.test(c.long_term_level),
      ],
      ["place", "hype", "Its industry is at peak hype", (c) => c.hype_level === "peak"],
      [
        "place",
        "crowded",
        `More than ${PER_INDUSTRY} companies in the same industry`,
        (c) => industries.get(c.industry_name) > PER_INDUSTRY,
      ],
      [
        "place",
        "leaving",
        "Meets a rule for leaving, or can be replaced",
        (c) => Boolean(c.leaving) || c.replaceable,
      ],
      ["place", "offer", "Not on offer at your broker yet", (c) => c.buyable === false],
    ];
    return rules.map(([group, rule, label, test]) => {
      const found = health.filter(test);
      return { group, rule, label, n: found.length, slugs: found.map((c) => c.slug) };
    });
  },
});

dash.calc("moves", {
  title: "Share price moves",
  description:
    "Each company's latest close against the last close before our first review of it, and against the last close before our review of it before the latest round (its latest review, if the latest round did not review it).",
  inputs: ["prices", "research_log"],
  fn: (prices, log) => {
    const latest = window.WRL.latestRound(log);
    // a round reviews only some companies, so each is measured from its own reviews
    const reviewed = d3.rollup(
      log,
      (rows) => rows.map((r) => r.date).sort(),
      (r) => r.slug,
    );
    return d3
      .groups(prices, (p) => p.slug)
      .map(([slug, list]) => {
        const own = reviewed.get(slug) ?? [latest];
        const first = own[0];
        const prev = own.filter((d) => d < latest).at(-1) ?? first;
        const before = (date) => list.filter((p) => p.date < date).at(-1) ?? list[0];
        const start = before(first);
        const base = before(prev);
        const last = list.at(-1);
        const change = (from) => Math.round((last.close / from.close - 1) * 1000) / 10;
        return {
          slug,
          start_date: start.date,
          start_close: start.close,
          prev_date: base.date,
          prev_close: base.close,
          last_date: last.date,
          last_close: last.close,
          since_start_pct: change(start),
          since_prev_pct: change(base),
        };
      });
  },
});

dash.calc("positions_total", {
  title: "All positions together, in euros",
  description: "Cost, value and gain of every open position, added up in EUR.",
  inputs: ["positions"],
  fn: (positions) => {
    const known = positions.filter((p) => p.cost_eur != null && p.value_eur != null);
    const cost = d3.sum(known, (p) => p.cost_eur);
    const value = d3.sum(known, (p) => p.value_eur);
    return [
      {
        positions: positions.length,
        cost_eur: Math.round(cost * 100) / 100,
        value_eur: Math.round(value * 100) / 100,
        gain_eur: Math.round((value - cost) * 100) / 100,
        gain_eur_pct: cost ? Math.round((value / cost - 1) * 1000) / 10 : null,
      },
    ];
  },
});

dash.calc("attention", {
  title: "Companies that need attention",
  description:
    "Of the companies the latest round reviewed: those whose view it changed, whose checks it judged, whose price moved 5% or more since our review of them before it, or that you hold far from your cost. Holdings come first.",
  inputs: ["research_log", "moves", "checks", "positions", "position_signals"],
  fn: (log, moves, checks, positions, signals) => {
    const held = new Set(positions.map((p) => p.slug));
    const far = new Map(
      signals
        .filter((s) => s.kind === "holding_down" || s.kind === "holding_up")
        .map((s) => [s.slug, s.title]),
    );
    const last = window.WRL.latestRound(log);
    const move = new Map(moves.map((m) => [m.slug, m.since_prev_pct]));
    return log
      .filter((r) => r.date === last)
      .map((r) => {
        const judged = checks.filter((c) => c.slug === r.slug && c.judged === last);
        const count = (status) => judged.filter((c) => c.status === status).length;
        const moved = move.get(r.slug) ?? null;
        const before = log.filter((x) => x.slug === r.slug && x.date < last).at(-1);
        return {
          slug: r.slug,
          company: r.company,
          standing: r.standing,
          change: r.change,
          changed: window.WRL.MOVED.includes(r.change),
          was: before ? before.standing : "open",
          since_prev_pct: moved,
          big_move: moved != null && Math.abs(moved) >= window.WRL.MOVE_FLAG,
          judged: judged.length,
          passed: count("passed"),
          partly: count("partly"),
          failed: count("failed"),
          dropped: count("dropped"),
          held: held.has(r.slug),
          far_from_cost: far.get(r.slug) ?? null,
        };
      })
      .filter((a) => a.changed || a.big_move || a.judged || a.far_from_cost)
      .sort(
        (a, b) =>
          b.held - a.held ||
          b.changed - a.changed ||
          Math.abs(b.since_prev_pct ?? 0) - Math.abs(a.since_prev_pct ?? 0),
      );
  },
});
