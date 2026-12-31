// Briefing
(() => {
  const W = window.WRL;

  dash.draw("last-round", (el) => {
    const last = W.latestRound(W.rows("research_log"));
    el.textContent = last ? W.day(W.parse(last)) : "—";
  });
  dash.draw("company-count", (el) => {
    el.textContent = W.ok("stance_now") ? String(W.rows("stance_now").length) : "—";
  });
  for (const standing of W.ORDER) {
    dash.draw(`n-${standing}`, (el) => {
      const row = W.rows("standing_counts").find((r) => r.standing === standing);
      el.textContent = row ? String(row.n) : "—";
    });
  }
  dash.draw("move-flag", (el) => {
    el.textContent = String(W.MOVE_FLAG);
  });

  dash.draw("latest-moves", (el) => {
    const log = W.rows("research_log");
    if (!log.length) {
      el.textContent = "—";
      return;
    }
    const last = W.latestRound(log);
    const round = log.filter((r) => r.date === last);
    const moved = round.filter((r) => W.MOVED.includes(r.change));
    // a company's first review sets its thesis; it neither moves it nor leaves it unchanged
    const firsts = round.filter((r) => r.change === "first review").length;
    const same = round.length - moved.length - firsts;
    const newcomers =
      firsts === 1
        ? "1 company had its first review"
        : `${firsts} companies had their first review`;
    // a round reviews only the companies with something new; the others keep their last review
    const untouched =
      new Set(log.filter((r) => r.date <= last).map((r) => r.slug)).size - round.length;
    const joined = log.filter((r) => r.date > last).map((r) => r.company);
    const rest =
      (untouched
        ? ` It left ${untouched} ${untouched === 1 ? "company" : "companies"} untouched.`
        : "") + (joined.length ? ` Since then ${joined.join(" and ")} had a first review.` : "");
    const companies = (n) => (n === 1 ? "1 company is" : `${n} companies are`);
    el.replaceChildren();
    if (!moved.length) {
      const reviewed =
        same === 1 ? "the one company it reviewed is" : `the ${same} it reviewed are`;
      el.textContent =
        (!firsts
          ? `no thesis moved; ${untouched ? reviewed : `all ${same} companies are`} unchanged.`
          : same
            ? `no thesis moved; ${companies(same)} unchanged and ${newcomers}.`
            : `no thesis moved; ${newcomers}.`) + rest;
      return;
    }
    moved.forEach((r, i) => {
      if (i) el.append(i === moved.length - 1 ? " and " : ", ");
      // a review can confirm the view the company already had: that is no turn
      const before = log.filter((x) => x.slug === r.slug && x.date < last).at(-1);
      const again = before != null && before.standing === r.standing;
      const verdict = W.el("span", null, again ? ` ${r.change} again` : ` turned ${r.change}`);
      verdict.dataset.source = "research_log";
      verdict.dataset.field = "change";
      verdict.dataset.row = String(log.indexOf(r));
      el.append(W.el("b", null, r.company), verdict);
    });
    const others = same ? `; the other ${same === 1 ? "one is" : `${same} are`} unchanged` : "";
    el.append(`${others}${firsts ? `${same ? ", and" : ";"} ${newcomers}` : ""}.${rest}`);
  });

  const series = (prices, slug, from) =>
    (prices.get(slug) ?? [])
      .filter((p) => p.date >= from)
      .map((p) => ({ date: W.parse(p.date), close: p.close }));
  const nextLine = (slug) => {
    const next = W.upcoming(slug)[0];
    return next ? `Next: ${W.day(W.parse(next.date))}, ${W.eventTitle(next)}` : null;
  };

  dash.draw("attention-cards", (el) => {
    el.replaceChildren();
    const flagged = W.rows("attention");
    if (!flagged.length) {
      el.append(
        W.el(
          "p",
          "wrl-caption",
          W.ok("attention") ? "Nothing stands out in the latest round." : "—",
        ),
      );
      return;
    }
    const companies = W.byKey("companies");
    const moves = W.byKey("moves");
    const prices = W.priceMap();
    for (const a of flagged) {
      const co = companies.get(a.slug);
      const move = moves.get(a.slug);
      const card = W.el("article", `wrl-card wrl-v-${a.standing}`);
      const top = W.el("div", "wrl-card-top");
      top.append(W.el("b", null, a.company), W.chip(a.standing));
      const tags = W.el("div", "wrl-tags");
      if (a.held) tags.append(W.el("span", "wrl-tag wrl-tag-strong", "You hold this"));
      if (a.far_from_cost)
        tags.append(W.el("span", "wrl-tag", a.far_from_cost.replace(/ \(.*$/, "")));
      if (a.changed) {
        const now = W.STANCE[a.standing].label;
        tags.append(
          W.el(
            "span",
            "wrl-tag wrl-tag-strong",
            a.was === a.standing
              ? `${now} again`
              : `${W.STANCE[a.was].label} → ${now.toLowerCase()}`,
          ),
        );
      }
      if (a.since_prev_pct != null && (a.big_move || a.changed)) {
        const tag = W.el("span", "wrl-tag");
        const figure = W.el(
          "span",
          a.since_prev_pct >= 0 ? "wrl-good" : "wrl-bad",
          W.pct(a.since_prev_pct),
        );
        figure.dataset.source = "attention";
        figure.dataset.field = "since_prev_pct";
        figure.dataset.where = `slug=${a.slug}`;
        tag.append(figure, ` since ${move ? W.day(W.parse(move.prev_date)) : "the round before"}`);
        tags.append(tag);
      }
      if (a.judged) {
        const parts = [
          ["passed", a.passed],
          ["partly", a.partly],
          ["failed", a.failed],
          ["dropped", a.dropped],
        ]
          .filter(([, n]) => n)
          .map(([word, n]) => `${n} ${word}`);
        tags.append(W.el("span", "wrl-tag", `Checks judged: ${parts.join(", ")}`));
      }
      card.append(top, tags);
      const rests = W.grounds(co);
      if (rests) card.append(rests);
      if (move) {
        card.append(
          W.spark(series(prices, a.slug, move.start_date), {
            w: 240,
            h: 44,
            split: W.parse(move.prev_date),
            label: `${a.company} share price since first review; ${W.pct(a.since_prev_pct)} since the round before`,
          }),
        );
      }
      const note = W.el("p");
      W.text(note, co?.last_note);
      card.append(note);
      const next = nextLine(a.slug);
      if (next) card.append(W.el("p", "wrl-muted", next));
      const open = W.el("button", "wrl-btn", "Read the breakdown");
      open.type = "button";
      open.setAttribute("aria-label", `Read the breakdown for ${a.company}`);
      open.addEventListener("click", () => W.go("company", a.slug));
      card.append(open);
      el.append(card);
    }
  });

  dash.draw("pos-total", (el) => {
    const total = W.rows("positions_total")[0];
    if (!total?.positions) {
      el.textContent = "";
      return;
    }
    const figure = (field, text, cls) => {
      const span = W.el("b", cls, text);
      span.dataset.source = "positions_total";
      span.dataset.field = field;
      span.dataset.row = "0";
      return span;
    };
    el.replaceChildren(
      "Together they cost ",
      figure("cost_eur", W.euro(total.cost_eur)),
      " and are worth ",
      figure("value_eur", W.euro(total.value_eur)),
      ": ",
      figure(
        "gain_eur_pct",
        W.pct(total.gain_eur_pct),
        total.gain_eur >= 0 ? "wrl-good" : "wrl-bad",
      ),
      ".",
    );
  });

  dash.draw("position-cards", (el) => {
    el.replaceChildren();
    const positions = W.rows("positions");
    if (!positions.length) {
      el.append(
        W.el(
          "p",
          "wrl-caption",
          W.ok("positions")
            ? 'No positions recorded. Tell Claude about a trade ("I bought 2 shares of X at 41.40") and it appears here after the next update.'
            : "—",
        ),
      );
      return;
    }
    const stance = W.byKey("stance_now");
    const latest = W.latestRound(W.rows("research_log"));
    const prices = W.priceMap();
    const scores = W.byKey("scores");
    const farFromCost = new Map(
      W.rows("position_signals")
        .filter((s) => s.kind === "holding_down" || s.kind === "holding_up")
        .map((s) => [s.slug, s.title]),
    );
    for (const p of positions) {
      const standing = stance.get(p.slug)?.standing ?? "open";
      const card = W.el("article", `wrl-card wrl-v-${standing}`);
      const top = W.el("div", "wrl-card-top");
      top.append(W.el("b", null, p.company), W.chip(standing));
      const gain = W.el("div", "wrl-pos-gain");
      const figure = W.el("b", p.gain_pct >= 0 ? "wrl-good" : "wrl-bad", W.pct(p.gain_pct));
      figure.dataset.source = "positions";
      figure.dataset.field = "gain_pct";
      figure.dataset.where = `slug=${p.slug}`;
      gain.append(
        figure,
        W.el("span", "wrl-muted", `since ${W.day(W.parse(p.opened))}, in ${p.ccy}`),
      );
      card.append(top, gain);
      // a holding the latest round did not review says when we last did (its grounds are in
      // the score's reasons below, whose thesis reason ends with them)
      const reviewed = stance.get(p.slug)?.last_date;
      if (reviewed && reviewed < latest)
        card.append(
          W.el(
            "p",
            "wrl-muted",
            `Not reviewed in the latest round; last reviewed ${W.day(W.parse(reviewed))}.`,
          ),
        );
      const score = scores.get(p.slug);
      const chip = W.verdictChip(score);
      chip.dataset.source = "scores";
      chip.dataset.field = "action";
      chip.dataset.where = `slug=${p.slug}`;
      card.append(chip);
      card.append(...W.verdictLines(score));
      if (score?.reasons) {
        const why = W.el("p", "wrl-why");
        const text = W.el("span");
        W.text(text, `Score ${Math.round(score.score)} of 100. ${score.reasons}`);
        why.append(W.el("b", null, "Why: "), text);
        card.append(why);
      }
      const warning = farFromCost.get(p.slug);
      if (warning) card.append(W.el("p", "wrl-why wrl-bad", warning.replace(/ \(.*$/, ".")));
      const since = d3.utcFormat("%Y-%m-%d")(d3.utcDay.offset(W.parse(p.opened), -7));
      const points = (prices.get(p.slug) ?? [])
        .filter((x) => x.date >= since)
        .map((x) => ({ date: W.parse(x.date), close: x.close }));
      card.append(
        W.spark(points, {
          w: 240,
          h: 44,
          split: W.parse(p.opened),
          label: `${p.company} share price since you bought; ${W.pct(p.gain_pct)} against your cost`,
        }),
      );
      card.append(
        W.el(
          "p",
          null,
          `${W.fmt(p.shares, Number.isInteger(p.shares) ? 0 : 4)} shares · cost ${W.money(p.cost, p.ccy)} (${W.fmt(p.avg_cost, 2)} a share) · worth ${W.money(p.value, p.ccy)}`,
        ),
      );
      card.append(
        W.el(
          "p",
          "wrl-muted",
          p.cost_eur == null
            ? "No euro cost: the trade is older than the stored exchange rates."
            : `In euros: ${W.euro(p.cost_eur)} → ${W.euro(p.value_eur)}, ${W.pct(p.gain_eur_pct)}`,
        ),
      );
      const next = nextLine(p.slug);
      if (next) card.append(W.el("p", "wrl-muted", next));
      const open = W.el("button", "wrl-btn", "Read the breakdown");
      open.type = "button";
      open.setAttribute("aria-label", `Read the breakdown for ${p.company}`);
      open.addEventListener("click", () => W.go("company", p.slug));
      card.append(open);
      el.append(card);
    }
  });

  // the thresholds most companies use, as logged with the score; a few companies have a line of
  // their own (an established company without three profitable years needs more to buy)
  const usualLine = (field) => {
    const counts = d3.rollup(
      W.rows("scores").filter((s) => s[field] != null),
      (v) => v.length,
      (s) => s[field],
    );
    return [...counts].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0]?.[0];
  };
  for (const field of ["buy_from", "sell_to"]) {
    dash.draw(field.replace("_", "-"), (el) => {
      const line = usualLine(field);
      el.textContent = W.fmt(line, 0);
      // its source is a company on that line, not simply the first one
      el.dataset.row = String(
        Math.max(
          0,
          W.rows("scores").findIndex((s) => s[field] === line),
        ),
      );
    });
  }
  dash.draw("own-lines", (el) => {
    const buyFrom = usualLine("buy_from");
    const own = W.rows("scores").filter((s) => s.buy_from != null && s.buy_from !== buyFrom);
    const lines = [...new Set(own.map((s) => s.buy_from))].sort((a, b) => a - b);
    el.textContent = own.length
      ? ` ${own.length === 1 ? "One company needs" : `${own.length} companies need`} ${lines.map((v) => W.fmt(v, 0)).join(" or ")} to buy instead, marked by a short green line on ${own.length === 1 ? "its row" : "their rows"}.`
      : "";
  });

  // each part's push on the score: 25 points x its weighted score, shared by the parts present
  const contributions = (parts) => {
    const total = d3.sum(parts, (p) => p.weight);
    return W.PARTS.map((part) => parts.find((p) => p.part === part.key))
      .filter(Boolean)
      .map((p) => ({ ...p, points: (25 * p.weight * p.score) / total }));
  };
  const VERDICT_COLOUR = { buy: "var(--color-ok)", sell: "var(--color-bad)" };
  const verdictColour = (verdict) => VERDICT_COLOUR[verdict] ?? "var(--color-fg-muted)";

  // the companies with a call, each a way into its breakdown
  const calls = (name, verdict) =>
    dash.draw(name, (el) => {
      el.replaceChildren();
      const found = W.rows("scores").filter((s) => s.verdict === verdict);
      if (!found.length) {
        el.textContent = W.ok("scores") ? "None right now." : "—";
        return;
      }
      for (const s of found) {
        const open = W.el(
          "button",
          "wrl-call",
          `${s.company} ${Math.round(s.score)}${s.held ? " · held" : ""}`,
        );
        open.type = "button";
        open.setAttribute(
          "aria-label",
          `Read the breakdown for ${s.company}, score ${Math.round(s.score)}`,
        );
        open.addEventListener("click", () => W.go("company", s.slug));
        el.append(open);
      }
    });
  calls("call-buy", "buy");
  calls("call-sell", "sell");

  // one dot per company on the 0 to 100 scale, with the sell and buy zones behind
  dash.draw("score-chart", (el) => {
    el.replaceChildren();
    const scores = W.rows("scores");
    if (!scores.length) {
      el.textContent = dash.data("scores").status === "error" ? "The scores failed to load." : "—";
      return;
    }
    const parts = d3.group(W.rows("score_parts"), (p) => p.slug);
    // companies with a verdict first: a score without one may rest on a single part
    const list = [...scores].sort(
      (a, b) => (a.verdict == null) - (b.verdict == null) || (b.score ?? -1) - (a.score ?? -1),
    );
    const width = Math.max(300, el.clientWidth);
    const narrow = width < 560;
    const rowH = 26;
    const top = 24;
    const bottom = top + list.length * rowH;
    const mid = (i) => top + i * rowH + rowH / 2;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${bottom + 22}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `Decision scores of ${list.length} companies, those with a verdict first, highest first: ${list
          .slice(0, 3)
          .map((s) => `${s.company} ${Math.round(s.score)}`)
          .join(", ")}`,
      );
    el.append(svg.node());
    const short = (name) => (narrow && name.length > 14 ? `${name.slice(0, 13)}…` : name);
    const names = svg
      .append("g")
      .selectAll("text")
      .data(list)
      .join("text")
      .attr("class", "wrl-strong wrl-click")
      .text((d) => `${short(d.company)}${d.held ? " ·held" : ""}`)
      .attr("y", (_, i) => mid(i) + 4)
      .on("click", (_, d) => W.go("company", d.slug));
    const labelW = Math.max(0, ...names.nodes().map((n) => n.getComputedTextLength())) + 12;
    names.attr("x", labelW - 12).attr("text-anchor", "end");
    // the score, and the call in words only where there is one to act on
    const right = svg
      .append("g")
      .selectAll("text")
      .data(list)
      .join("text")
      .attr("y", (_, i) => mid(i) + 4);
    right
      .append("tspan")
      .style("fill", "var(--color-fg)")
      .text((d) => (d.score == null ? "—" : Math.round(d.score)));
    if (!narrow)
      right
        .filter((d) => d.score != null && d.verdict !== "hold")
        .append("tspan")
        .text((d) => ` · ${d.action}`);
    const rightW = Math.max(0, ...right.nodes().map((n) => n.getComputedTextLength())) + 12;
    const x = d3
      .scaleLinear()
      .domain([0, 100])
      .range([labelW + 8, width - rightW - 8]);
    right.attr("x", width - rightW + 8);
    const buyFrom = usualLine("buy_from");
    const sellTo = usualLine("sell_to");
    const zones =
      buyFrom == null || sellTo == null
        ? []
        : [
            [0, sellTo, "var(--color-bad)", "Sell", "Consider selling"],
            [sellTo, buyFrom, null, "Hold", "Hold"],
            [buyFrom, 100, "var(--color-ok)", "Buy", "Consider buying"],
          ];
    const band = svg.insert("g", ":first-child");
    for (const [a, b, colour, brief, label] of zones) {
      if (colour)
        band
          .append("rect")
          .attr("x", x(a))
          .attr("width", x(b) - x(a))
          .attr("y", top - 4)
          .attr("height", bottom - top + 4)
          .style("fill", colour)
          .style("opacity", 0.1);
      band
        .append("text")
        .text(x(b) - x(a) > 130 ? label : brief)
        .attr("x", (x(a) + x(b)) / 2)
        .attr("y", 13)
        .attr("text-anchor", "middle");
    }
    const axis = svg.append("g");
    for (const t of [...new Set([0, sellTo, 50, buyFrom, 100])]
      .filter((v) => v != null)
      .sort((a, b) => a - b)) {
      axis
        .append("line")
        .attr("x1", x(t))
        .attr("x2", x(t))
        .attr("y1", top - 4)
        .attr("y2", bottom)
        .style("stroke", t === 50 ? "var(--cds-chart-axis)" : "var(--cds-chart-grid)");
      axis
        .append("text")
        .text(t)
        .attr("x", x(t))
        .attr("y", bottom + 16)
        .attr("text-anchor", "middle");
    }
    const box = W.tip(el);
    const push = (p) =>
      `${W.PARTS.find((q) => q.key === p.part).label} ${p.points > 0 ? "+" : "−"}${Math.round(Math.abs(p.points))}`;
    list.forEach((d, i) => {
      const row = svg
        .append("g")
        .attr("class", "wrl-click")
        .on("click", () => W.go("company", d.slug));
      row
        .append("rect")
        .attr("x", labelW)
        .attr("width", Math.max(0, width - labelW))
        .attr("y", top + i * rowH)
        .attr("height", rowH)
        .style("fill", "transparent");
      for (const [line, colour] of [
        [d.buy_from, "var(--color-ok)"],
        [d.sell_to, "var(--color-bad)"],
      ]) {
        if (line == null || line === (colour === "var(--color-ok)" ? buyFrom : sellTo)) continue;
        row
          .append("line")
          .attr("x1", x(line))
          .attr("x2", x(line))
          .attr("y1", mid(i) - 8)
          .attr("y2", mid(i) + 8)
          .style("stroke", colour)
          .style("stroke-width", 2);
        row
          .append("text")
          .text(W.fmt(line, 0))
          .attr("x", x(line) + 5)
          .attr("y", mid(i) + 4)
          .style("fill", colour)
          .style("font-size", "11px");
      }
      if (d.score != null) {
        const colour = verdictColour(d.verdict);
        row
          .append("line")
          .attr("x1", x(50))
          .attr("x2", x(d.score))
          .attr("y1", mid(i))
          .attr("y2", mid(i))
          .style("stroke", colour)
          .style("stroke-width", 2);
        // filled when the score carries a verdict, hollow when it does not yet
        row
          .append("circle")
          .attr("cx", x(d.score))
          .attr("cy", mid(i))
          .attr("r", 6)
          .style("fill", d.verdict ? colour : "var(--color-bg)")
          .style("stroke", d.verdict ? "var(--color-bg)" : colour)
          .style("stroke-width", 2);
      }
      const pushes = contributions(parts.get(d.slug) ?? []).filter(
        (p) => Math.abs(p.points) >= 0.5,
      );
      const up = pushes.filter((p) => p.points > 0).sort((a, b) => b.points - a.points);
      const down = pushes.filter((p) => p.points < 0).sort((a, b) => a.points - b.points);
      const lines = [
        `${d.company}: ${d.score == null ? "no score" : Math.round(d.score)} · ${d.action}`,
        up.length ? `Up: ${up.map(push).join(", ")}` : null,
        down.length ? `Down: ${down.map(push).join(", ")}` : null,
        d.gate ? `Why: ${d.gate}.` : null,
        d.buy_from != null &&
        d.buy_from !== buyFrom &&
        !(d.gate ?? "").includes(W.fmt(d.buy_from, 0))
          ? `Its buy line is ${W.fmt(d.buy_from, 0)}.`
          : null,
      ];
      row
        .on("pointermove", (event) => {
          const [px, py] = d3.pointer(event, el);
          box.show(lines, px, py);
        })
        .on("pointerleave", box.hide);
    });
  });

  dash.draw("candidates", (ul) => {
    ul.replaceChildren();
    const found = W.rows("scores").filter((s) => s.verdict === "buy" && !s.held);
    if (!found.length) {
      ul.append(
        W.el(
          "li",
          null,
          W.ok("scores")
            ? `No company you don't hold scores ${usualLine("buy_from") ?? ""} or more at the moment.`
            : "—",
        ),
      );
      return;
    }
    const stance = W.byKey("stance_now");
    const seen = new Set();
    for (const c of found) {
      const li = document.createElement("li");
      li.dataset.key = c.slug;
      const body = document.createElement("div");
      const why = W.el("p", "wrl-why");
      const text = W.el("span");
      W.text(text, `Score ${Math.round(c.score)} of 100. ${c.reasons ?? ""}`, seen);
      why.append(W.el("b", null, "Why: "), text);
      const open = W.el("button", "wrl-btn", "Read the breakdown");
      open.type = "button";
      open.setAttribute("aria-label", `Read the breakdown for ${c.company}`);
      open.addEventListener("click", () => W.go("company", c.slug));
      body.append(W.verdictChip(c), ...W.verdictLines(c), why, open);
      li.append(W.chip(stance.get(c.slug)?.standing ?? "open", c.company), body);
      ul.append(li);
    }
  });

  // the latest results' revenue and margin signals, one row per company, in the file's order
  dash.draw("results", (ul) => {
    ul.replaceChildren();
    const rows = W.rows("results_signals");
    if (!rows.length) {
      ul.append(
        W.el(
          "li",
          null,
          W.ok("results_signals") ? "No revenue or margin change past these limits." : "—",
        ),
      );
      return;
    }
    const stance = W.byKey("stance_now");
    const seen = new Set();
    for (const [slug, found] of d3.group(rows, (r) => r.slug)) {
      const li = document.createElement("li");
      li.dataset.key = slug;
      const body = document.createElement("div");
      // one source note for the company, or one per line when its lines come from both
      const oneSource = new Set(found.map((r) => r.source)).size === 1;
      for (const r of found) {
        const line = W.el("p", "wrl-why");
        W.text(line, r.title, seen);
        body.append(line);
        if (!oneSource) body.append(W.el("p", "wrl-result", `${W.resultSource(r)}.`));
      }
      const held = found[0].held ? " You hold it." : "";
      if (oneSource) body.append(W.el("p", "wrl-result", `${W.resultSource(found[0])}.${held}`));
      else if (held) body.append(W.el("p", "wrl-result", held.trim()));
      const open = W.el("button", "wrl-btn", "Read the breakdown");
      open.type = "button";
      open.setAttribute("aria-label", `Read the breakdown for ${found[0].company}`);
      open.addEventListener("click", () => W.go("company", slug));
      body.append(open);
      li.append(W.chip(stance.get(slug)?.standing ?? "open", found[0].company), body);
      ul.append(li);
    }
  });

  const LIST_CHANGES_SHOWN = 10;
  const OWNER_REASON = "The owner's choice"; // the reason a change by hand gets when none is given
  const BENCH_SHOWN = 12;
  // who joined and who left, newest first, by the selection's own rules or by hand
  const LIST_RULE = {
    candidate: "a better candidate",
    drastic_change: "a drastic change",
    does_not_perform: "it does not perform",
    industry: "its industry is in decline",
    displaced: "a better candidate took its place",
    owner: "your choice",
  };
  dash.draw("list-changes", (ul) => {
    ul.replaceChildren();
    const rows = W.rows("changes");
    if (!rows.length) {
      ul.append(
        W.el(
          "li",
          null,
          W.ok("changes") ? "No company has joined or left since the selection began." : "—",
        ),
      );
      return;
    }
    for (const r of rows.slice(0, LIST_CHANGES_SHOWN)) {
      const li = document.createElement("li");
      li.dataset.key = r.key;
      const body = document.createElement("div");
      const on = W.fullDay(W.parse(r.date));
      const rule = LIST_RULE[r.rule] ?? r.rule;
      const said = {
        added: `Joined on ${on}: ${rule}.`,
        retired: `Left on ${on}: ${rule}.`,
        buyable: `You can buy it since ${on}.`,
        not_buyable: `Followed without being on offer since ${on}.`,
      };
      body.append(W.el("p", "wrl-why", said[r.change] ?? `${r.change} on ${on}`));
      if (r.reason !== OWNER_REASON) body.append(W.el("p", "wrl-result", r.reason));
      li.append(W.el("b", null, r.company), body);
      ul.append(li);
    }
  });

  const LOOK = { promote: "Worth a place", watch: "Not now", drop: "Not for us" };
  const lookOf = (r) => {
    if (r.verdict == null) return r.shortlisted ? "Next to be read" : "Not read yet";
    const second =
      r.verdict !== "promote"
        ? ""
        : r.second_agrees == null
          ? ", second reader pending"
          : r.second_agrees
            ? ", second reader agrees"
            : ", second reader objects";
    return `${LOOK[r.verdict]}${second} (${W.day(W.parse(r.looked))})`;
  };
  // the opening of a text: its first sentence, and the next while that is still short
  const opening = (text) => {
    let said = "";
    for (const sentence of text.split(/(?<=[.?!])\s+(?=[A-Z])/)) {
      said = said ? `${said} ${sentence}` : sentence;
      if (said.length >= 100) break;
    }
    return said;
  };
  // a first look's verdict, with the main reason and when the company can be read again
  const lookCell = (r) => {
    const td = W.el("td", "wrl-left");
    const reason = r.verdict === "promote" ? r.case_for : r.risks;
    if (r.verdict == null || !reason) {
      td.textContent = lookOf(r);
      return td;
    }
    const lines = [opening(reason)];
    if (r.look_again) {
      const why =
        r.look_again === r.next_results
          ? "when its next results are due"
          : "when this look has run out";
      lines.push(`Can be read again from ${W.day(W.parse(r.look_again))}, ${why}.`);
    }
    td.append(W.explained(lookOf(r), `${r.name}: ${LOOK[r.verdict].toLowerCase()}`, lines));
    return td;
  };
  const offerOf = (r) =>
    r.buyable_checked
      ? r.buyable
        ? "Yes"
        : "Not yet"
      : `Probably ${r.buyable ? "yes" : "not yet"}`;
  dash.draw("bench-rows", (tbody) => {
    tbody.replaceChildren();
    // the first ones, and every one due for a first look, however far down it stands
    const rows = W.rows("bench").filter((r, i) => i < BENCH_SHOWN || r.shortlisted);
    if (!rows.length) {
      const cell = W.el(
        "td",
        "wrl-left",
        W.ok("bench") ? "No company passes the screen at the moment." : "—",
      );
      cell.colSpan = 7;
      const row = document.createElement("tr");
      row.append(cell);
      tbody.append(row);
      return;
    }
    for (const r of rows) {
      const row = document.createElement("tr");
      row.dataset.key = r.symbol;
      row.append(
        W.el("td", null, r.rank == null ? "—" : String(r.rank)),
        W.el("td", "wrl-left", r.name),
        W.el("td", "wrl-left", r.industry_name ?? "—"),
        W.el("td", null, W.pct(r.relative_pct)),
        W.el("td", null, W.fmt(r.market_cap_eur_bn, 1)),
        W.el("td", "wrl-left", offerOf(r)),
        lookCell(r),
      );
      tbody.append(row);
    }
  });

  // ---- watchlist health
  const SHORT_HIGH = 20; // per cent of the free float; the warning the short interest signal uses
  const listed = (value) => (typeof value === "string" ? JSON.parse(value) : (value ?? []));
  const companyButton = (slug, text) => {
    const button = W.el("button", "wrl-call", text);
    button.type = "button";
    button.addEventListener("click", () => W.go("company", slug));
    return button;
  };
  const companyButtons = (companies) => {
    const box = W.el("div", "wrl-names");
    for (const c of companies) box.append(companyButton(c.slug, c.company));
    return box;
  };
  const tableRow = (key, ...cells) => {
    const row = document.createElement("tr");
    row.dataset.key = key;
    row.append(...cells);
    return row;
  };
  const wrapped = (node) => {
    const td = W.el("td", "wrl-left wrl-wrap");
    td.append(node);
    return td;
  };
  const health = () => W.rows("company_health");
  const sectorStats = () => W.rows("sector_stats");
  const tile = (name, value, note) => {
    dash.draw(name, (b) => {
      b.textContent = value() ?? "—";
    });
    dash.draw(`${name}-note`, (span) => {
      span.textContent = note() ?? "";
    });
  };
  const screenCount = (problem) =>
    W.rows("screen_results").find((r) => r.problem === problem)?.companies ?? 0;
  tile(
    "health-n",
    () => health().length || null,
    () => {
      const size = W.rows("list_limits")[0];
      return size && `target ${size.target}, between ${size.min} and ${size.max}`;
    },
  );
  tile(
    "health-held",
    () => (W.ok("company_health") ? health().filter((c) => c.held).length : null),
    () =>
      health()
        .filter((c) => c.held)
        .map((c) => c.company)
        .join(", "),
  );
  tile(
    "health-small",
    () => (W.ok("company_health") ? health().filter((c) => c.small_bet).length : null),
    () =>
      W.ok("company_health")
        ? `and ${health().filter((c) => !c.small_bet).length} established`
        : null,
  );
  tile(
    "health-sectors",
    () =>
      sectorStats().length
        ? `${sectorStats().filter((s) => s.companies).length} of ${sectorStats().length}`
        : null,
    () => {
      const top = d3.greatest(sectorStats(), (s) => s.companies);
      return top && `most in ${top.sector}: ${W.fmt(top.share_pct, 0)}%`;
    },
  );
  tile(
    "health-passed",
    () => (W.ok("screen_results") ? screenCount("passed") : null),
    () =>
      W.ok("screen_results")
        ? `of ${d3.sum(W.rows("screen_results"), (r) => r.companies)} looked at`
        : null,
  );

  dash.draw("sector-radar", (el) => {
    el.replaceChildren();
    const rows = sectorStats();
    if (!rows.length) {
      el.append(W.el("p", "wrl-caption", "—"));
      return;
    }
    const width = Math.min(el.clientWidth || 440, 520);
    const narrow = width < 420;
    const labelRoom = narrow ? 98 : 108;
    const radius = width / 2 - labelRoom;
    const height = 2 * radius + 84;
    const cx = width / 2;
    const cy = height / 2;
    const STEP = 10;
    const top = Math.max(
      STEP,
      Math.ceil(d3.max(rows, (r) => Math.max(r.share_pct, r.candidate_share_pct)) / STEP) * STEP,
    );
    const r = d3.scaleLinear().domain([0, top]).range([0, radius]);
    const turn = (2 * Math.PI) / rows.length;
    const at = (i, distance) => [
      cx + distance * Math.sin(i * turn),
      cy - distance * Math.cos(i * turn),
    ];
    const outline = (field) =>
      `M${rows.map((row, i) => at(i, r(row[field])).join(",")).join("L")}Z`;
    const svg = d3
      .create("svg")
      .attr("width", width)
      .attr("height", height)
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .style("margin", "0 auto")
      .style("max-width", "100%")
      .attr(
        "aria-label",
        `Radar of ${rows.length} market sectors. Largest in the watchlist: ${[...rows]
          .sort((a, b) => b.companies - a.companies)
          .slice(0, 3)
          .map((s) => `${s.sector} ${s.companies}`)
          .join(", ")}. The table beside it has every number.`,
      );
    el.append(svg.node());
    for (const level of d3.range(STEP, top + 1, STEP)) {
      svg
        .append("path")
        .attr("d", `M${rows.map((_, i) => at(i, r(level)).join(",")).join("L")}Z`)
        .style("fill", "none")
        .style("stroke", "var(--cds-chart-grid)");
    }
    rows.forEach((_, i) => {
      const [x, y] = at(i, radius);
      svg
        .append("line")
        .attr("x1", cx)
        .attr("y1", cy)
        .attr("x2", x)
        .attr("y2", y)
        .style("stroke", "var(--cds-chart-grid)");
    });
    const [listColour, benchColour] = dash.colors;
    svg
      .append("path")
      .attr("d", outline("share_pct"))
      .style("fill", listColour)
      .style("fill-opacity", 0.1)
      .style("stroke", listColour)
      .style("stroke-width", 2)
      .style("stroke-linejoin", "round");
    svg
      .append("path")
      .attr("d", outline("candidate_share_pct"))
      .style("fill", "none")
      .style("stroke", benchColour)
      .style("stroke-width", 2)
      .style("stroke-linejoin", "round");
    rows.forEach((row, i) => {
      for (const [field, n, colour] of [
        ["share_pct", row.companies, listColour],
        ["candidate_share_pct", row.candidates, benchColour],
      ]) {
        if (!n) continue;
        const [x, y] = at(i, r(row[field]));
        svg
          .append("circle")
          .attr("cx", x)
          .attr("cy", y)
          .attr("r", 4)
          .style("fill", colour)
          .style("stroke", "var(--color-bg)")
          .style("stroke-width", 2);
      }
      if (row.held) {
        const [x, y] = at(i, radius);
        svg
          .append("circle")
          .attr("cx", x)
          .attr("cy", y)
          .attr("r", 5)
          .style("fill", "var(--color-fg)")
          .style("stroke", "var(--color-bg)")
          .style("stroke-width", 2);
      }
    });
    // the scale's numbers stand between two corners, clear of the lines
    for (const level of d3.range(STEP, top + 1, STEP)) {
      const [x, y] = at(rows.length - 1.5, r(level) * Math.cos(turn / 2));
      svg
        .append("text")
        .text(`${level}%`)
        .attr("x", x)
        .attr("y", y + 4)
        .attr("text-anchor", "middle")
        .attr("class", "wrl-strong")
        .style("paint-order", "stroke")
        .style("stroke", "var(--color-bg)")
        .style("stroke-width", 3);
    }
    rows.forEach((row, i) => {
      const [x, y] = at(i, radius + 14);
      const side = Math.sin(i * turn);
      const anchor = Math.abs(side) < 0.1 ? "middle" : side > 0 ? "start" : "end";
      const words = row.sector.split(" ");
      const label = svg
        .append("text")
        .attr("text-anchor", anchor)
        .attr("y", y + 4 - (words.length - 1) * (y < cy ? 12 : 4));
      if (row.companies) label.attr("class", "wrl-strong");
      if (narrow) label.style("font-size", "11px");
      words.forEach((word, k) => {
        label
          .append("tspan")
          .text(word)
          .attr("x", x)
          .attr("dy", k ? 15 : 0);
      });
    });
    const box = W.tip(el);
    const offset = (el.clientWidth - width) / 2;
    rows.forEach((row, i) => {
      const wedge = d3.arc()({
        innerRadius: 0,
        outerRadius: radius + 30,
        startAngle: (i - 0.5) * turn,
        endAngle: (i + 0.5) * turn,
      });
      const lines = [
        row.sector,
        `Watchlist: ${row.companies} (${W.fmt(row.share_pct, 0)}%)`,
        `Candidates: ${row.candidates} (${W.fmt(row.candidate_share_pct, 0)}%), from ${row.screened} looked at`,
        row.held ? `You hold ${row.held}` : null,
      ];
      svg
        .append("path")
        .attr("d", wedge)
        .attr("transform", `translate(${cx},${cy})`)
        .style("fill", "transparent")
        .on("pointerenter pointermove", (event) => {
          const [x, y] = d3.pointer(event, svg.node());
          box.show(lines, x + Math.max(0, offset), y);
        })
        .on("pointerleave", () => box.hide());
    });
  });

  const bySize = () =>
    [...sectorStats()].sort(
      (a, b) =>
        b.companies - a.companies ||
        b.candidates - a.candidates ||
        a.sector.localeCompare(b.sector),
    );
  dash.draw("sector-count-rows", (tbody) => {
    tbody.replaceChildren(
      ...bySize().map((s) =>
        tableRow(
          s.sector,
          W.el("td", "wrl-left", s.sector),
          W.el("td", null, String(s.companies)),
          W.el("td", null, String(s.held)),
          W.el("td", null, String(s.candidates)),
        ),
      ),
    );
  });
  const words = (names, last) =>
    names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} ${last} ${names.at(-1)}`;
  dash.draw("sector-gaps", (p) => {
    const rows = sectorStats();
    const empty = rows.filter((s) => !s.companies).map((s) => s.sector.toLowerCase());
    const thin = rows.filter((s) => s.companies === 1).map((s) => s.sector.toLowerCase());
    const said = [
      empty.length
        ? `No company in ${words(empty, "or")}.`
        : "Every sector has at least one company.",
      thin.length ? `Only one ${thin.length > 1 ? "each " : ""}in ${words(thin, "and")}.` : null,
    ];
    p.textContent = rows.length ? said.filter(Boolean).join(" ") : "—";
  });
  dash.draw("sector-rows", (tbody) => {
    const views = (s) => {
      const td = W.el("td", "wrl-left");
      for (const view of W.ORDER) {
        if (!s[view]) continue;
        const part = W.el("span", `wrl-v-${view}`);
        const glyph = W.el("span", null, W.STANCE[view].glyph);
        glyph.style.color = W.STANCE[view].color;
        part.append(glyph, ` ${s[view]}  `);
        part.setAttribute("aria-label", `${s[view]} ${W.STANCE[view].label.toLowerCase()} `);
        part.setAttribute("role", "img");
        part.style.marginRight = "8px";
        td.append(part);
      }
      return td;
    };
    // how many companies' industries we rate good, neutral and poor, each number naming them
    const outlook = (s) => {
      const td = W.el("td", "wrl-left");
      const companies = health().filter((c) => c.sector === s.sector);
      for (const [level, word] of [
        ["tailwind", "good"],
        ["neutral", "neutral"],
        ["headwind", "poor"],
      ]) {
        if (!s[level]) continue;
        const found = companies.filter((c) => c.long_term_level?.endsWith(level));
        const lines = found.map(
          (c) =>
            `${c.company}: ${c.industry_name}${c.long_term_level.startsWith("strong_") ? ` (very ${word})` : ""}`,
        );
        if (td.hasChildNodes()) td.append(", ");
        td.append(W.explained(`${s[level]} ${word}`, `Industry outlook ${word}`, lines));
      }
      return td;
    };
    tbody.replaceChildren(
      ...bySize()
        .filter((s) => s.companies)
        .map((s) =>
          tableRow(
            s.sector,
            W.el("td", "wrl-left", s.sector),
            W.el("td", null, W.fmt(s.avg_score, 0)),
            views(s),
            outlook(s),
            W.el("td", null, s.with_trend ? `${s.above} of ${s.with_trend}` : "—"),
            W.el("td", null, W.pct(s.return_3m_pct)),
            wrapped(companyButtons(health().filter((c) => c.sector === s.sector))),
          ),
        ),
    );
  });

  const HYGIENE_GROUP = {
    work: "Is our work up to date?",
    place: "Does each company still deserve its place?",
  };
  dash.draw("hygiene-rows", (tbody) => {
    tbody.replaceChildren();
    const companies = new Map(health().map((c) => [c.slug, c]));
    let group = null;
    for (const h of W.rows("hygiene")) {
      if (h.group !== group) {
        group = h.group;
        const head = W.el("th", "wrl-left wrl-group", HYGIENE_GROUP[group]);
        head.colSpan = 3;
        head.scope = "rowgroup";
        const row = document.createElement("tr");
        row.append(head);
        tbody.append(row);
      }
      const found = listed(h.slugs)
        .map((slug) => companies.get(slug))
        .filter(Boolean);
      const count = W.el("td", h.n ? null : "wrl-good", h.n ? String(h.n) : "✓ none");
      tbody.append(
        tableRow(h.rule, W.el("td", "wrl-left", h.label), count, wrapped(companyButtons(found))),
      );
    }
  });

  const moodList = () =>
    health()
      .filter((c) => c.small_bet === (W.state.mood === "small"))
      .sort((a, b) => (b.vs_sma200_pct ?? -Infinity) - (a.vs_sma200_pct ?? -Infinity));
  dash.draw("mood-line", (p) => {
    const list = moodList();
    if (!list.length) {
      p.textContent = "—";
      return;
    }
    const trend = list.filter((c) => c.vs_sma200_pct != null);
    const companies = (n) => `${n} ${n === 1 ? "company" : "companies"}`;
    const shorted = list.filter((c) => c.short_pct >= SHORT_HIGH).length;
    p.textContent =
      `${trend.filter((c) => c.vs_sma200_pct > 0).length || "None"} of ${trend.length} shares are above their 200-day average. ` +
      `Insiders bought at ${companies(list.filter((c) => c.buyers).length)} and sold at ${companies(list.filter((c) => c.sellers).length)}, of the ${list.filter((c) => c.buyers != null).length} whose insider trades we can follow. ` +
      `${shorted ? `At ${companies(shorted)}` : "At none"}, ${SHORT_HIGH}% or more of the shares are sold short.`;
  });
  dash.draw("mood-rows", (tbody) => {
    const TREND_DAYS = 200;
    const trendCell = ({ vs_sma200_pct: value, price_days: days }) => {
      const td = W.el("td", "wrl-left");
      if (value == null) {
        td.textContent = days < TREND_DAYS ? `Too new: ${days} of ${TREND_DAYS} days` : "—";
        return td;
      }
      const line = W.el("span", "wrl-trend");
      const track = document.createElement("i");
      const bar = document.createElement("i");
      const half = Math.min(100, Math.abs(value)) / 2; // the bar runs from -100% to +100%
      bar.style.width = `${half}%`;
      bar.style.left = value < 0 ? `${50 - half}%` : "50%";
      bar.style.background = value < 0 ? "var(--color-bad)" : "var(--color-ok)";
      bar.style.borderRadius = value < 0 ? "4px 0 0 4px" : "0 4px 4px 0";
      track.append(bar);
      line.append(track, W.el("span", null, W.pct(value)));
      td.append(line);
      return td;
    };
    const name = (c) => {
      const td = W.el("td", "wrl-left");
      td.append(companyButton(c.slug, c.company));
      if (c.held) td.append(W.badge());
      return td;
    };
    const short = (c) =>
      c.short_pct == null
        ? "—"
        : `${c.short_pct >= SHORT_HIGH ? "⚠ high, " : ""}${W.fmt(c.short_pct)}%${c.short_of === "shares" ? " of all shares" : ""}`;
    const insiders = (n, some) => W.el("td", n ? some : "wrl-muted", n == null ? "—" : String(n));
    tbody.replaceChildren(
      ...moodList().map((c) =>
        tableRow(
          c.slug,
          name(c),
          trendCell(c),
          insiders(c.buyers, "wrl-good"),
          insiders(c.sellers, null),
          W.el("td", c.short_pct >= SHORT_HIGH ? "wrl-bad" : null, short(c)),
        ),
      ),
    );
  });

  const SCREEN_RESULT = {
    passed: "Passes",
    "not cheap against its peers": "Not cheap against similar companies",
    "on a market we do not follow": "Traded on a market we do not follow",
    "its industry faces a headwind": "Its industry has a poor outlook",
    "too small": "Too small",
    "its industry is at a hype peak": "Its industry is at peak hype",
    "neither profitable nor funded": "No profit and not enough cash",
    "too much debt": "Too much debt",
    "no multiple to compare": "No price measure to compare it on",
  };
  dash.draw("screen-rows", (tbody) => {
    const rows = W.rows("screen_results");
    const most = d3.max(rows, (r) => r.companies);
    tbody.replaceChildren(
      ...rows.map((r) => {
        const bar = W.el("span", "wrl-count-bar");
        const fill = document.createElement("i");
        fill.style.width = `${(100 * r.companies) / most}%`;
        fill.style.background = r.problem === "passed" ? dash.colors[1] : "var(--cds-chart-muted)";
        bar.append(fill, W.el("span", null, String(r.companies)));
        const cell = W.el("td", "wrl-left");
        cell.append(bar);
        return tableRow(
          r.problem,
          W.el("td", "wrl-left", SCREEN_RESULT[r.problem] ?? r.problem),
          cell,
        );
      }),
    );
  });
  document.querySelectorAll(".wrl-k-list").forEach((i) => {
    i.style.background = dash.colors[0];
  });
  document.querySelectorAll(".wrl-k-bench").forEach((i) => {
    i.style.background = dash.colors[1];
  });

  for (const standing of W.ORDER) {
    dash.draw(`board-${standing}`, (el) => {
      el.replaceChildren();
      const moves = W.byKey("moves");
      const prices = W.priceMap();
      const holdings = W.held();
      const latest = W.latestRound(W.rows("research_log"));
      const list = W.rows("stance_now")
        .filter((s) => s.standing === standing)
        .sort((a, b) => a.company.localeCompare(b.company));
      if (!list.length) {
        el.append(W.el("p", "wrl-caption", W.ok("stance_now") ? "None" : "—"));
        return;
      }
      for (const s of list) {
        const move = moves.get(s.slug);
        const tile = W.el("button", "wrl-btile");
        tile.type = "button";
        // a company the latest round did not review shows when we last did
        const since = s.last_date !== latest ? `reviewed ${W.day(W.parse(s.last_date))}` : null;
        tile.setAttribute(
          "aria-label",
          `${s.company}${holdings.has(s.slug) ? ", held" : ""}${since ? `, last ${since}` : ""}: open the breakdown`,
        );
        const change = W.el(
          "span",
          move == null ? "" : move.since_prev_pct >= 0 ? "wrl-good" : "wrl-bad",
          W.pct(move?.since_prev_pct),
        );
        change.dataset.source = "moves";
        change.dataset.field = "since_prev_pct";
        change.dataset.where = `slug=${s.slug}`;
        const sub = W.el("span", "wrl-btile-sub");
        sub.append(change);
        if (since) sub.append(W.el("span", "wrl-muted", ` · ${since}`));
        const name = W.el("span", "wrl-btile-name", s.company);
        if (holdings.has(s.slug)) name.append(W.badge());
        tile.append(name);
        if (move)
          tile.append(
            W.spark(series(prices, s.slug, move.start_date), {
              w: 84,
              h: 30,
              split: W.parse(move.prev_date),
              label: "",
            }),
          );
        tile.append(sub);
        tile.addEventListener("click", () => W.go("company", s.slug));
        el.append(tile);
      }
    });
  }

  // the open checks a date answers: those that wait for its results, or for that very day
  const checksOn = (e) =>
    W.openChecks(e.slug).filter(
      (c) => c.date === e.date && (c.answered_by === "day" || e.kind === "results"),
    );
  const answers = (n) => `answers ${W.openCount(n)}`;

  // month grids: one cell per day, one pill per event
  const iso = d3.utcFormat("%Y-%m-%d");
  const showEvent = (key) => {
    W.state.event = key;
    document.querySelectorAll(".wrl-ev").forEach((pill) => {
      pill.setAttribute("aria-pressed", String(pill.dataset.key === key));
    });
    ["cal-head", "cal-why", "cal-watch", "cal-checks", "cal-actions"].forEach((name) => {
      dash.draw(name);
    });
    document.querySelectorAll(".wrl-cal-detail").forEach((panel) => {
      panel.scrollIntoView({ block: "nearest" });
    });
  };
  dash.draw("cal-grid", (el) => {
    el.replaceChildren();
    if (!W.ok("calendar")) {
      el.textContent = dash.data("calendar").status === "error" ? "The dates failed to load." : "—";
      return;
    }
    const from = W.today();
    const last = d3.utcMonth.offset(
      d3.utcMonth.floor(d3.utcDay.offset(from, W.HORIZON_WEEKS * 7)),
      1,
    );
    const byDay = d3.group(W.upcoming(), (e) => e.date);
    const stance = W.byKey("stance_now");
    const narrow = el.clientWidth < 520;
    const holdings = W.held();
    const picked = W.event()?.key;
    for (let month = d3.utcMonth.floor(from); month < last; month = d3.utcMonth.offset(month, 1)) {
      const box = W.el("div", "wrl-month");
      const days = W.el("div", "wrl-days");
      for (const name of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        days.append(W.el("span", "wrl-dow", narrow ? name[0] : name));
      const end = d3.utcMonth.offset(month, 1);
      // whole weeks, from this week on: weeks already past are left out
      const first = d3.max([d3.utcMonday.floor(month), d3.utcMonday.floor(from)]);
      for (let day = first; day < d3.utcMonday.ceil(end); day = d3.utcDay.offset(day, 1)) {
        const cell = W.el("div", "wrl-day");
        days.append(cell);
        if (day < month || day >= end) continue;
        if (day < from) cell.classList.add("wrl-day-past");
        if (+day === +from) cell.classList.add("wrl-day-today");
        cell.append(W.el("span", "wrl-day-n", String(day.getUTCDate())));
        for (const e of byDay.get(iso(day)) ?? []) {
          const pill = W.el(
            "button",
            `wrl-ev wrl-v-${stance.get(e.slug)?.standing ?? "open"}${e.kind === "results" ? " wrl-ev-results" : ""}${e.confirmed ? "" : " wrl-ev-open"}${holdings.has(e.slug) ? " wrl-ev-held" : ""}`,
          );
          pill.type = "button";
          pill.dataset.key = e.key;
          pill.append(document.createElement("i"));
          if (!narrow) pill.append(W.el("span", null, e.company));
          const waiting = checksOn(e).length;
          pill.setAttribute(
            "aria-label",
            `${e.company}${holdings.has(e.slug) ? " (held)" : ""}, ${W.fullDay(W.parse(e.date))}: ${W.eventTitle(e)}${waiting ? `, ${answers(waiting)}` : ""}`,
          );
          pill.setAttribute("aria-pressed", String(e.key === picked));
          pill.addEventListener("click", () => showEvent(e.key));
          cell.append(pill);
        }
      }
      box.append(W.el("h3", "wrl-h3", d3.utcFormat("%B %Y")(month)), days);
      el.append(box);
    }
  });
  const picked = (name, fn) =>
    dash.draw(name, (el) => {
      const e = W.event();
      if (!e) {
        el.replaceChildren();
        if (el.tagName === "P") el.textContent = W.ok("calendar") ? "No dates ahead." : "—";
        return;
      }
      fn(el, e);
    });
  picked("cal-head", (el, e) => {
    const standing = W.byKey("stance_now").get(e.slug)?.standing ?? "open";
    const title = W.el("p", "wrl-note-company");
    title.append(W.link(W.eventTitle(e), e.url));
    const line = W.el("div", "wrl-note-head");
    line.append(W.el("b", null, e.company));
    if (W.held().has(e.slug)) line.append(W.badge());
    line.append(
      W.chip(standing),
      W.el(
        "span",
        "wrl-muted",
        `${d3.utcFormat("%A %-d %B %Y")(W.parse(e.date))} · ${W.eventStatus(e)}`,
      ),
    );
    el.replaceChildren(line, title);
  });
  picked("cal-why", (el, e) => W.text(el, e.why ?? "No note has been written for this date yet."));
  picked("cal-watch", (el, e) =>
    W.text(el, e.watch ?? "No note has been written for this date yet."),
  );
  picked("cal-checks", (el, e) => {
    const found = checksOn(e);
    el.replaceChildren();
    if (!found.length) return;
    const list = W.el("ul", "wrl-questions");
    list.append(...found.map((c) => W.el("li", null, c.question)));
    el.append(W.el("p", "wrl-label", `It ${answers(found.length)}`), list);
  });
  picked("cal-actions", (el, e) => {
    const open = W.el("button", "wrl-btn", "Read the company breakdown");
    open.type = "button";
    open.addEventListener("click", () => W.go("company", e.slug));
    el.replaceChildren(open);
  });
  dash.draw("cal-agenda", (ul) => {
    ul.replaceChildren();
    const events = W.upcoming();
    if (!events.length) {
      ul.append(W.el("li", null, W.ok("calendar") ? "No dates ahead." : "—"));
      return;
    }
    const stance = W.byKey("stance_now");
    const holdings = W.held();
    const seen = new Set();
    for (const e of events) {
      const li = document.createElement("li");
      li.dataset.key = e.key;
      const body = document.createElement("div");
      const head = W.el("p");
      head.append(W.chip(stance.get(e.slug)?.standing ?? "open", e.company));
      if (holdings.has(e.slug)) head.append(W.badge());
      head.append(
        " · ",
        W.link(W.eventTitle(e), e.url),
        W.el("span", "wrl-muted", ` · ${W.eventStatus(e)}`),
      );
      const waiting = checksOn(e).length;
      if (waiting) head.append(W.el("span", "wrl-muted", ` · ${answers(waiting)}`));
      body.append(head);
      if (e.why) {
        const why = W.el("p");
        W.text(why, e.why, seen);
        body.append(why);
      }
      if (e.watch) {
        const watch = W.el("p", "wrl-result");
        W.text(watch, e.watch, seen);
        watch.prepend(W.el("b", null, "Looking for: "));
        body.append(watch);
      }
      li.append(W.el("span", null, d3.utcFormat("%a %-d %b %Y")(W.parse(e.date))), body);
      ul.append(li);
    }
  });
})();
