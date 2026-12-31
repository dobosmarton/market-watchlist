// Company breakdown
(() => {
  const W = window.WRL;
  // the dashboard hands a row's nested value (a list of slugs, of evidence, of key facts) over as JSON text
  const listOf = (value) => {
    if (Array.isArray(value)) return value;
    if (typeof value !== "string") return [];
    try {
      const parsed = JSON.parse(value);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  };
  const company = (name, fn) =>
    dash.draw(name, (el) => {
      const co = W.current();
      if (!co) {
        el.replaceChildren();
        if (el.tagName !== "UL" && el.tagName !== "TBODY" && el.tagName !== "SELECT")
          el.textContent = "—";
        return;
      }
      fn(el, co);
    });
  const marked = (el, text, source, field, slug, cls) => {
    const span = W.el("span", cls, text);
    span.dataset.source = source;
    span.dataset.field = field;
    span.dataset.where = `slug=${slug}`;
    el.replaceChildren(span);
  };

  dash.draw("company-pick", (select) => {
    select.replaceChildren();
    const list = W.order();
    for (const standing of W.ORDER) {
      const group = document.createElement("optgroup");
      group.label = W.STANCE[standing].label;
      list
        .filter((c) => c.view === standing)
        .forEach((c) => {
          group.append(new Option(c.company, c.slug));
        });
      if (group.children.length) select.append(group);
    }
    const co = W.current();
    if (co) select.value = co.slug;
    select.onchange = () => W.go("company", select.value, false);
  });

  company("co-head", (el, co) => {
    const meta = W.el("div", "wrl-co-meta");
    meta.append(
      W.chip(co.view),
      W.el(
        "span",
        null,
        co.view_since
          ? `since ${W.day(W.parse(co.view_since))}`
          : "no round has moved the thesis yet",
      ),
      W.el("span", null, `last reviewed ${W.day(W.parse(co.last_review))}`),
      W.el("span", null, co.theme),
      W.el("span", null, co.status_now),
    );
    const name = W.el("h2", "wrl-co-name", co.company);
    if (W.held().has(co.slug)) name.append(W.badge());
    el.replaceChildren(name, meta);
  });
  company("co-close", (el, co) => {
    const v = W.byKey("valuation").get(co.slug);
    if (!v) {
      el.textContent = "—";
      return;
    }
    marked(el, `${W.price(v.price)} ${v.quote_ccy}`, "valuation", "price", co.slug);
  });
  for (const [name, field] of [
    ["co-since-prev", "since_prev_pct"],
    ["co-since-start", "since_start_pct"],
  ]) {
    company(name, (el, co) => {
      const move = W.byKey("moves").get(co.slug);
      if (!move) {
        el.textContent = "—";
        return;
      }
      marked(
        el,
        W.pct(move[field]),
        "moves",
        field,
        co.slug,
        move[field] >= 0 ? "wrl-good" : "wrl-bad",
      );
    });
  }
  company("co-mcap", (el, co) => {
    const v = W.byKey("valuation").get(co.slug);
    if (!v?.market_cap_eur_bn) {
      el.textContent = "—";
      return;
    }
    marked(el, `€${W.fmt(v.market_cap_eur_bn, 2)}bn`, "valuation", "market_cap_eur_bn", co.slug);
  });
  company("co-open-checks", (el, co) => {
    const all = W.rows("checks").filter((c) => c.slug === co.slug);
    el.textContent = W.ok("checks")
      ? `${all.filter((c) => c.status === "open").length} of ${all.length}`
      : "—";
  });
  const position = (name, fn) =>
    company(name, (el, co) => {
      const p = W.rows("positions").find((x) => x.slug === co.slug);
      if (!p) {
        el.textContent = "—";
        return;
      }
      fn(el, p);
    });
  position("co-pos-shares", (el, p) =>
    marked(el, W.fmt(p.shares, Number.isInteger(p.shares) ? 0 : 4), "positions", "shares", p.slug),
  );
  position("co-pos-cost", (el, p) =>
    marked(el, W.money(p.cost, p.ccy), "positions", "cost", p.slug),
  );
  position("co-pos-value", (el, p) =>
    marked(el, W.money(p.value, p.ccy), "positions", "value", p.slug),
  );
  position("co-pos-gain", (el, p) =>
    marked(
      el,
      W.pct(p.gain_pct),
      "positions",
      "gain_pct",
      p.slug,
      p.gain_pct >= 0 ? "wrl-good" : "wrl-bad",
    ),
  );
  position("co-pos-gain-eur", (el, p) => {
    if (p.gain_eur_pct == null) {
      el.textContent = "—";
      return;
    }
    marked(
      el,
      W.pct(p.gain_eur_pct),
      "positions",
      "gain_eur_pct",
      p.slug,
      p.gain_eur_pct >= 0 ? "wrl-good" : "wrl-bad",
    );
  });
  company("co-trades", (ul, co) => {
    ul.replaceChildren();
    for (const t of W.rows("trades")
      .filter((x) => x.slug === co.slug)
      .reverse()) {
      const li = document.createElement("li");
      li.dataset.key = t.key;
      const body = document.createElement("div");
      body.append(
        W.el(
          "p",
          null,
          `${t.side === "buy" ? "Bought" : "Sold"} ${W.fmt(t.shares, Number.isInteger(t.shares) ? 0 : 4)} at ${W.money(t.price, t.ccy)}${t.fee ? `, fee ${W.fmt(t.fee, 2)}` : ""}`,
        ),
      );
      body.append(
        W.el(
          "p",
          "wrl-result",
          t.side === "sell" && t.realised != null
            ? `Realised ${W.money(t.realised, t.ccy)}; ${W.fmt(t.shares_after, Number.isInteger(t.shares_after) ? 0 : 4)} shares left`
            : `${W.fmt(t.shares_after, Number.isInteger(t.shares_after) ? 0 : 4)} shares held after it, at a cost of ${W.money(t.cost_basis, t.ccy)}`,
        ),
      );
      li.append(W.el("span", null, W.fullDay(W.parse(t.date))), body);
      ul.append(li);
    }
  });

  company("co-view-note", (el, co) =>
    W.text(
      el,
      co.view_note ??
        "No round has moved the thesis since the first review, so there is no view either way yet.",
    ),
  );
  company("co-view-grounds", (el, co) => {
    el.replaceChildren(...[W.grounds(co)].filter(Boolean));
  });
  company("co-last-note", (el, co) => {
    if (co.view_since && co.view_since === co.last_review)
      el.textContent =
        "Our latest review is the one that set this view, so its finding is the text above.";
    else W.text(el, co.last_note);
  });
  company("co-thesis", (el, co) => W.text(el, co.thesis));
  company("co-business", (el, co) => W.text(el, co.business));
  company("co-facts", (el, co) => {
    const facts = listOf(co.facts);
    el.replaceChildren(
      ...facts.flatMap(([label, value]) => [W.el("dt", null, label), W.el("dd", null, value)]),
    );
    el.hidden = !facts.length;
  });
  company("co-update-date", (el, co) => {
    el.textContent = W.fullDay(W.parse(co.update_date));
  });
  for (const part of ["interpretation", "reported", "news", "price_note", "next"]) {
    company(`co-md-${part}`, (el, co) =>
      W.md(el, part === "reported" ? `${co.period_line}\n\n${co.reported}` : co[part]),
    );
  }
  company("co-signals", (el, co) =>
    W.md(el, `**Signals to track:** ${co.signals}\n\n**Risks to investigate:** ${co.risks}`),
  );

  company("co-price", (el, co) => {
    el.replaceChildren();
    const all = (W.priceMap().get(co.slug) ?? []).map((p) => ({
      date: W.parse(p.date),
      close: p.close,
    }));
    if (!all.length) {
      el.textContent = dash.data("prices").status === "error" ? "The prices failed to load." : "—";
      return;
    }
    const log = W.rows("research_log").filter((r) => r.slug === co.slug);
    const move = W.byKey("moves").get(co.slug);
    const ccy = W.byKey("valuation").get(co.slug)?.quote_ccy ?? "";
    const firstRound = log.length ? W.parse(log[0].date) : all[0].date;
    const from = W.state.range === "year" ? all[0].date : d3.utcDay.offset(firstRound, -12);
    const points = all.filter((p) => p.date >= from);
    const last = points.at(-1);
    const width = Math.max(300, el.clientWidth);
    const height = width < 560 ? 250 : 330;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `${co.company} daily closing share price in ${ccy}, with each research round marked`,
      );
    el.append(svg.node());
    const top = 46;
    const y = d3
      .scaleLinear()
      .domain(d3.extent(points, (p) => p.close))
      .nice(4)
      .range([height - 26, top]);
    const yTicks = y.ticks(4);
    const axis = svg
      .append("g")
      .selectAll("text")
      .data(yTicks)
      .join("text")
      .text((t) => W.price(t))
      .attr("y", (t) => y(t) + 4);
    const left = Math.max(0, ...axis.nodes().map((n) => n.getComputedTextLength())) + 10;
    axis.attr("x", left - 6).attr("text-anchor", "end");
    const endLabel = svg.append("text").attr("class", "wrl-strong").text(W.price(last.close));
    const right = endLabel.node().getComputedTextLength() + 14;
    const x = d3
      .scaleUtc()
      .domain([points[0].date, last.date])
      .range([left, width - right]);
    endLabel.attr("x", x(last.date) + 8).attr("y", y(last.close) + 4);
    // the period we have followed it
    svg
      .append("rect")
      .attr("x", x(d3.max([firstRound, points[0].date])))
      .attr("y", top)
      .attr("width", Math.max(0, x(last.date) - x(d3.max([firstRound, points[0].date]))))
      .attr("height", height - 26 - top)
      .style("fill", "var(--cds-chart-grid)")
      .style("opacity", 0.35);
    svg
      .append("g")
      .selectAll("line")
      .data(yTicks)
      .join("line")
      .attr("x1", left)
      .attr("x2", width - right)
      .attr("y1", (t) => y(t))
      .attr("y2", (t) => y(t))
      .style("stroke", "var(--cds-chart-grid)");
    const xTicks = x.ticks(Math.max(2, Math.floor((width - left - right) / 90)));
    svg
      .append("g")
      .selectAll("text")
      .data(xTicks)
      .join("text")
      .text((t) => (W.state.range === "year" ? d3.utcFormat("%b %y")(t) : W.day(t)))
      .attr("x", (t) => x(t))
      .attr("y", height - 8)
      .attr("text-anchor", "middle");
    // results days
    const reported = [
      ...new Set(
        W.rows("calendar")
          .filter((e) => e.slug === co.slug && e.kind === "results")
          .map((e) => e.date),
      ),
    ]
      .map(W.parse)
      .filter((d) => d >= points[0].date && d <= last.date);
    const results = svg.append("g").selectAll("g").data(reported).join("g");
    results
      .append("line")
      .attr("x1", (d) => x(d))
      .attr("x2", (d) => x(d))
      .attr("y1", 18)
      .attr("y2", height - 26)
      .style("stroke", "var(--cds-chart-reference)")
      .style("stroke-width", 1.5);
    results
      .append("text")
      .text("Results")
      .attr("x", (d) => x(d))
      .attr("y", 12)
      .attr("text-anchor", "middle");
    svg
      .append("path")
      .datum(points)
      .attr(
        "d",
        d3
          .line()
          .x((p) => x(p.date))
          .y((p) => y(p.close)),
      )
      .style("fill", "none")
      .style("stroke", dash.colors[0])
      .style("stroke-width", 2)
      .style("stroke-linejoin", "round");
    svg
      .append("circle")
      .attr("cx", x(last.date))
      .attr("cy", y(last.close))
      .attr("r", 3.5)
      .style("fill", dash.colors[0]);

    // our own trades, and the average cost of what we hold
    const holding = W.rows("positions").find((x) => x.slug === co.slug);
    const trades = W.rows("trades")
      .filter((t) => t.slug === co.slug)
      .map((t) => ({ ...t, when: W.parse(t.date) }))
      .filter((t) => t.when >= points[0].date && t.when <= last.date);
    if (holding && holding.avg_cost >= y.domain()[0] && holding.avg_cost <= y.domain()[1]) {
      const from = x(d3.max([W.parse(holding.opened), points[0].date]));
      svg
        .append("line")
        .attr("x1", from)
        .attr("x2", width - right)
        .attr("y1", y(holding.avg_cost))
        .attr("y2", y(holding.avg_cost))
        .style("stroke", "var(--color-fg)")
        .style("stroke-width", 1.5)
        .style("stroke-dasharray", "5 4");
      svg
        .append("text")
        .attr("class", "wrl-strong")
        .text(`Your cost ${W.price(holding.avg_cost)}`)
        .attr("x", width - right - 6)
        .attr("text-anchor", "end")
        .attr("y", y(holding.avg_cost) + (holding.avg_cost > last.close ? -6 : 15));
    }
    const triangle = d3.symbol(d3.symbolTriangle, 90);
    svg
      .append("g")
      .selectAll("path")
      .data(trades)
      .join("path")
      .attr("d", triangle)
      .attr(
        "transform",
        (t) =>
          `translate(${x(t.when)}, ${t.side === "buy" ? height - 34 : top + 8})${t.side === "buy" ? "" : " rotate(180)"}`,
      )
      .style("fill", "var(--color-fg)")
      .style("stroke", "var(--color-bg)")
      .style("stroke-width", 1.5);
    svg
      .append("g")
      .selectAll("text")
      .data(trades)
      .join("text")
      .attr("class", "wrl-strong")
      .text(
        (t) =>
          `${t.side === "buy" ? "Bought" : "Sold"} ${W.fmt(t.shares, Number.isInteger(t.shares) ? 0 : 4)} at ${W.price(t.price)}`,
      )
      .attr("x", (t) => x(t.when) + 10)
      .attr("y", (t) => (t.side === "buy" ? height - 30 : top + 12));

    const at = d3.bisector((p) => p.date).right;
    const marks = log
      .map((r) => ({ ...r, when: W.parse(r.date) }))
      .filter((r) => r.when >= points[0].date)
      .map((r) => ({ ...r, point: points[Math.max(0, at(points, r.when) - 1)] }));
    const box = W.tip(el);
    const roundLines = (r) => [
      `Round of ${W.day(r.when)}: ${(W.CHANGE[r.change] ?? W.CHANGE.unchanged).label}`,
      r.effect.length > 190 ? `${r.effect.slice(0, 188)}…` : r.effect,
    ];
    const focus = svg.append("g").style("display", "none");
    focus
      .append("line")
      .attr("y1", top)
      .attr("y2", height - 26)
      .style("stroke", "var(--cds-chart-axis)");
    focus
      .append("circle")
      .attr("r", 4)
      .style("fill", dash.colors[0])
      .style("stroke", "var(--color-bg)")
      .style("stroke-width", 2);
    svg
      .append("rect")
      .attr("x", left)
      .attr("y", top)
      .attr("width", Math.max(0, width - left - right))
      .attr("height", height - 26 - top)
      .style("fill", "transparent")
      .on("pointermove", (event) => {
        const [px, py] = d3.pointer(event, el);
        const [sx] = d3.pointer(event);
        const p = points[d3.bisector((q) => q.date).center(points, x.invert(sx))];
        focus.style("display", null);
        focus.select("line").attr("x1", x(p.date)).attr("x2", x(p.date));
        focus.select("circle").attr("cx", x(p.date)).attr("cy", y(p.close));
        const near = marks.find((r) => r.point === p);
        const since = move
          ? `${W.pct(Math.round((p.close / move.start_close - 1) * 1000) / 10)} against the close before first review`
          : null;
        box.show(
          [
            `${W.fullDay(p.date)}: ${W.price(p.close)} ${ccy}`,
            since,
            ...(near ? roundLines(near) : []),
          ],
          px,
          py,
        );
      })
      .on("pointerleave", () => {
        focus.style("display", "none");
        box.hide();
      });

    const rounds = svg
      .append("g")
      .selectAll("g")
      .data(marks)
      .join("g")
      .attr("tabindex", 0)
      .attr("role", "img")
      .attr("aria-label", (r) => roundLines(r).join(". "))
      .on("focus", (_, r) => box.show(roundLines(r), x(r.point.date), y(r.point.close)))
      .on("blur", box.hide);
    const set = (r) => r.change !== "unchanged";
    rounds
      .append("circle")
      .attr("cx", (r) => x(r.point.date))
      .attr("cy", (r) => y(r.point.close))
      .attr("r", (r) => (set(r) ? 6.5 : 4))
      .style("fill", (r) =>
        set(r) ? (W.CHANGE[r.change] ?? W.CHANGE.unchanged).color : "var(--color-bg)",
      )
      .style("stroke", (r) => (set(r) ? "var(--color-bg)" : "var(--color-fg-muted)"))
      .style("stroke-width", (r) => (set(r) ? 2 : 1.5))
      .style("pointer-events", "none");
    rounds
      .filter(set)
      .append("text")
      .attr("class", "wrl-strong")
      .text((r) => (W.CHANGE[r.change] ?? W.CHANGE.unchanged).label)
      .attr("y", (r) => y(r.point.close) - 12)
      .style("pointer-events", "none")
      .each(function place(r) {
        const half = this.getComputedTextLength() / 2;
        d3.select(this)
          .attr("text-anchor", "middle")
          .attr("x", Math.max(left + half, Math.min(x(r.point.date), width - right - half)));
      });
  });

  // the decision score: the verdict, and each part with its push and reason
  company("co-score-head", (el, co) => {
    const score = W.byKey("scores").get(co.slug);
    el.replaceChildren();
    if (!score) {
      el.append(
        W.el("p", "wrl-caption", W.ok("scores") ? "No score yet: it needs research notes." : "—"),
      );
      return;
    }
    const big = W.el(
      "span",
      "wrl-big",
      score.score == null ? "—" : String(Math.round(score.score)),
    );
    big.dataset.source = "scores";
    big.dataset.field = "score";
    big.dataset.where = `slug=${co.slug}`;
    el.append(
      big,
      W.el("span", "wrl-muted", "of 100"),
      W.verdictChip(score),
      W.el(
        "span",
        "wrl-muted",
        `${score.coverage_pct}% of the weight has data${score.ruleset ? ` on the ${W.RULESET[score.ruleset] ?? score.ruleset} rules` : ""}${score.gate ? `; ${score.gate}` : ""}`,
      ),
    );
    const changed = W.verdictSince(score);
    if (changed) el.append(changed);
  });
  company("co-score-parts", (ul, co) => {
    ul.replaceChildren();
    const parts = W.rows("score_parts").filter((p) => p.slug === co.slug);
    const total = d3.sum(parts, (p) => p.weight);
    const seen = new Set();
    const ruleset = W.byKey("scores").get(co.slug)?.ruleset;
    const weighed = new Set(
      W.rows("score_weights")
        .filter((w) => w.ruleset === ruleset)
        .map((w) => w.part),
    );
    for (const part of W.PARTS) {
      if (weighed.size && !weighed.has(part.key)) continue;
      const found = parts.find((p) => p.part === part.key);
      const li = document.createElement("li");
      const head = W.el("div");
      head.append(
        W.el("p", null, part.label),
        W.el(
          "p",
          "wrl-result",
          found ? `weight ${Math.round(found.weight * 100)}%` : "no data yet",
        ),
      );
      const body = W.el("div");
      if (found) {
        const points = (25 * found.weight * found.score) / total;
        const svg = d3
          .create("svg")
          .attr("class", "wrl-part-bar")
          .attr("width", 160)
          .attr("height", 14)
          .attr("role", "img")
          .attr("aria-label", `${part.label}: ${found.score.toFixed(1)} on a scale from -2 to +2`);
        const x = d3.scaleLinear().domain([-2, 2]).range([1, 159]);
        svg
          .append("rect")
          .attr("x", 1)
          .attr("width", 158)
          .attr("y", 5)
          .attr("height", 4)
          .attr("rx", 2)
          .style("fill", "var(--cds-chart-grid)");
        svg
          .append("rect")
          .attr("x", Math.min(x(0), x(found.score)))
          .attr("width", Math.abs(x(found.score) - x(0)))
          .attr("y", 2)
          .attr("height", 10)
          .attr("rx", 2)
          .style("fill", found.score >= 0 ? "var(--color-ok)" : "var(--color-bad)");
        svg
          .append("line")
          .attr("x1", x(0))
          .attr("x2", x(0))
          .attr("y1", 0)
          .attr("y2", 14)
          .style("stroke", "var(--color-fg)");
        const line = W.el("p", "wrl-why");
        line.append(
          svg.node(),
          ` ${found.score >= 0 ? "+" : "−"}${Math.abs(found.score).toFixed(1)} of ±2, moving the score ${points >= 0 ? "up" : "down"} ${Math.abs(points).toFixed(1)} points`,
        );
        const reason = W.el("p");
        W.text(reason, found.reason, seen);
        body.append(line, reason);
      } else {
        body.append(
          W.el(
            "p",
            "wrl-muted",
            part.key === "history"
              ? "Needs three years of month-ends on the annual reports."
              : part.key === "peers"
                ? "Needs an industry file with at least three peers that have figures."
                : part.key === "thesis"
                  ? "Needs research notes."
                  : part.key === "funding"
                    ? "Needs an operating loss with cash going out, and cash on a filed balance sheet."
                    : part.key === "quality"
                      ? "Needs a return on capital from a filed annual report."
                      : part.key === "strength"
                        ? "Needs net debt and EBITDA, or interest cover, from filed figures."
                        : part.key === "progress"
                          ? "Needs two filed fiscal years, or for a pre-revenue company, research checks that were judged."
                          : part.key === "dilution"
                            ? "Needs filed share counts for earlier years."
                            : "Needs the industry's reading in its industry file.",
          ),
        );
      }
      li.append(head, body);
      ul.append(li);
    }
  });

  company("co-own-chart", (el, co) => {
    el.replaceChildren();
    const part = W.rows("score_parts").find((p) => p.slug === co.slug && p.part === "history");
    const series = part
      ? W.rows("own_history").filter((r) => r.slug === co.slug && r.metric === part.metric)
      : [];
    const past = series
      .filter((r) => !r.latest)
      .map((r) => ({ date: W.parse(r.date), value: r.value }));
    const today = series.find((r) => r.latest);
    if (!part || past.length < 2 || !today) {
      el.append(
        W.el(
          "p",
          "wrl-caption",
          W.ok("own_history")
            ? "Not enough history yet: the score needs three years of month-ends on the annual reports."
            : "—",
        ),
      );
      return;
    }
    const values = past.map((p) => p.value).sort(d3.ascending);
    const [low, median, high] = [0.1, 0.5, 0.9].map((q) => d3.quantile(values, q));
    const percentile = Math.round(
      (100 * values.filter((v) => v <= today.value).length) / values.length,
    );
    const width = Math.max(300, el.clientWidth);
    const height = 240;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `${co.company}: ${W.METRIC[part.metric]} month by month; today ${W.fmt(today.value)}, higher than ${percentile}% of past months`,
      );
    el.append(svg.node());
    const point = { date: W.parse(today.date), value: today.value };
    const all = [...past, point];
    const y = d3
      .scaleLinear()
      .domain(d3.extent(all, (p) => p.value))
      .nice(4)
      .range([height - 26, 24]);
    const yTicks = y.ticks(4);
    const axis = svg
      .append("g")
      .selectAll("text")
      .data(yTicks)
      .join("text")
      .text((t) => `${W.fmt(t)}x`)
      .attr("y", (t) => y(t) + 4);
    const left = Math.max(0, ...axis.nodes().map((n) => n.getComputedTextLength())) + 10;
    axis.attr("x", left - 6).attr("text-anchor", "end");
    const label = svg
      .append("text")
      .attr("class", "wrl-strong")
      .text(`today ${W.fmt(today.value)}x`);
    const right = label.node().getComputedTextLength() + 16;
    const x = d3
      .scaleUtc()
      .domain(d3.extent(all, (p) => p.date))
      .range([left, width - right]);
    svg
      .insert("rect", ":first-child")
      .attr("x", left)
      .attr("width", width - right - left)
      .attr("y", y(high))
      .attr("height", Math.max(0, y(low) - y(high)))
      .style("fill", "var(--cds-chart-grid)")
      .style("opacity", 0.8);
    svg
      .append("line")
      .attr("x1", left)
      .attr("x2", width - right)
      .attr("y1", y(median))
      .attr("y2", y(median))
      .style("stroke", "var(--cds-chart-reference)");
    svg
      .append("g")
      .selectAll("line")
      .data(yTicks)
      .join("line")
      .attr("x1", left)
      .attr("x2", width - right)
      .attr("y1", (t) => y(t))
      .attr("y2", (t) => y(t))
      .style("stroke", "var(--cds-chart-grid)")
      .style("opacity", 0.6);
    svg
      .append("g")
      .selectAll("text")
      .data(x.ticks(Math.max(2, Math.floor((width - left - right) / 90))))
      .join("text")
      .text((t) => d3.utcFormat("%Y")(t))
      .attr("x", (t) => x(t))
      .attr("y", height - 8)
      .attr("text-anchor", "middle");
    svg
      .append("path")
      .datum(past)
      .attr(
        "d",
        d3
          .line()
          .x((p) => x(p.date))
          .y((p) => y(p.value)),
      )
      .style("fill", "none")
      .style("stroke", dash.colors[0])
      .style("stroke-width", 2);
    svg
      .append("circle")
      .attr("cx", x(point.date))
      .attr("cy", y(point.value))
      .attr("r", 6)
      .style("fill", "var(--color-fg)")
      .style("stroke", "var(--color-bg)")
      .style("stroke-width", 2);
    label.attr("x", x(point.date) + 10).attr("y", y(point.value) + 4);
    svg
      .append("text")
      .text(`usual range ${W.fmt(low)}–${W.fmt(high)}x`)
      .attr("x", left + 6)
      .attr("y", Math.max(14, y(high) - 6));
    const box = W.tip(el);
    svg
      .append("rect")
      .attr("x", left)
      .attr("y", 20)
      .attr("width", width - right - left)
      .attr("height", height - 46)
      .style("fill", "transparent")
      .on("pointermove", (event) => {
        const [sx] = d3.pointer(event);
        const near = past[d3.bisector((p) => p.date).center(past, x.invert(sx))];
        const [px, py] = d3.pointer(event, el);
        box.show(
          [d3.utcFormat("%b %Y")(near.date), `${W.METRIC[part.metric]} ${W.fmt(near.value)}x`],
          px,
          py,
        );
      })
      .on("pointerleave", box.hide);
    el.append(
      W.el(
        "p",
        "wrl-caption",
        `${W.METRIC[part.metric]} today is higher than in ${percentile}% of the ${past.length} month-ends since ${d3.utcFormat("%b %Y")(past[0].date)}.`,
      ),
    );
  });

  company("co-peer-strip", (el, co) => {
    el.replaceChildren();
    const compare = W.rows("industry_compare").find((r) => r.slug === co.slug);
    const peers = W.rows("peers").filter((p) => p.slug === co.slug);
    if (!compare) {
      el.append(
        W.el(
          "p",
          "wrl-caption",
          W.ok("industry_compare") ? "No industry file places this company yet." : "—",
        ),
      );
      return;
    }
    const usable = peers.filter((p) => !p.excluded && p.value > 0);
    const points = [
      ...usable.map((p) => p.value),
      compare.value,
      compare.peer_median,
      compare.benchmark,
    ].filter((v) => v > 0);
    if (!points.length) {
      el.append(W.el("p", "wrl-caption", "No figures yet for this industry."));
      return;
    }
    const width = Math.max(300, el.clientWidth);
    const height = 92;
    const metric = W.METRIC[compare.metric];
    // the aggregated averages come out once a year, so each says which month it is from
    const averageOf = compare.benchmark_as_of
      ? d3.utcFormat("%B %Y")(W.parse(compare.benchmark_as_of))
      : null;
    const svg = d3
      .create("svg")
      .attr("width", "100%")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr(
        "aria-label",
        `${co.company}: ${metric} ${W.fmt(compare.value)} against a peer median of ${W.fmt(compare.peer_median)}`,
      );
    el.append(svg.node());
    const x = d3
      .scaleLog()
      .domain(d3.extent(points))
      .nice()
      .range([16, width - 16]);
    const lineY = 50;
    svg
      .append("line")
      .attr("x1", 16)
      .attr("x2", width - 16)
      .attr("y1", lineY)
      .attr("y2", lineY)
      .style("stroke", "var(--cds-chart-axis)");
    svg
      .append("g")
      .selectAll("text")
      .data(x.ticks(5).filter((_, i, all) => all.length < 6 || i % 2 === 0))
      .join("text")
      .text((t) => `${W.fmt(t, t < 10 ? 1 : 0)}x`)
      .attr("x", (t) => x(t))
      .attr("y", height - 4)
      .attr("text-anchor", "middle");
    const box = W.tip(el);
    svg
      .append("g")
      .selectAll("circle")
      .data(usable)
      .join("circle")
      .attr("cx", (p) => x(p.value))
      .attr("cy", lineY)
      .attr("r", 6)
      .style("fill", "var(--cds-chart-muted)")
      .style("stroke", "var(--color-bg)")
      .style("stroke-width", 2)
      .on("pointermove", (event, p) => {
        const [px, py] = d3.pointer(event, el);
        box.show([p.name, `${metric} ${W.fmt(p.value)}x`], px, py);
      })
      .on("pointerleave", box.hide);
    if (compare.peer_median > 0) {
      svg
        .append("line")
        .attr("x1", x(compare.peer_median))
        .attr("x2", x(compare.peer_median))
        .attr("y1", lineY - 14)
        .attr("y2", lineY + 14)
        .style("stroke", "var(--color-fg)")
        .style("stroke-width", 2);
      svg
        .append("text")
        .text(`median ${W.fmt(compare.peer_median)}x`)
        .attr("x", x(compare.peer_median))
        .attr("y", lineY + 28)
        .attr("text-anchor", "middle");
    }
    if (compare.benchmark > 0) {
      svg
        .append("path")
        .attr("d", d3.symbol(d3.symbolDiamond, 90))
        .attr("transform", `translate(${x(compare.benchmark)}, ${lineY})`)
        .style("fill", "var(--color-bg)")
        .style("stroke", "var(--color-fg)")
        .style("stroke-width", 1.5)
        .on("pointermove", (event) => {
          const [px, py] = d3.pointer(event, el);
          box.show(
            [
              `${compare.benchmark_region} ${compare.benchmark_industry} average`,
              `${metric} ${W.fmt(compare.benchmark)}x`,
              averageOf ? `As of ${averageOf}` : null,
            ],
            px,
            py,
          );
        })
        .on("pointerleave", box.hide);
    }
    if (compare.value > 0) {
      const standing = W.byKey("stance_now").get(co.slug)?.standing ?? "open";
      svg
        .append("circle")
        .attr("cx", x(compare.value))
        .attr("cy", lineY)
        .attr("r", 8)
        .attr("class", `wrl-v-${standing}`)
        .style("fill", "var(--wrl-c)")
        .style("stroke", "var(--color-bg)")
        .style("stroke-width", 2);
      const label = svg
        .append("text")
        .attr("class", "wrl-strong")
        .text(`${co.company} ${W.fmt(compare.value)}x`)
        .attr("y", lineY - 18);
      const half = label.node().getComputedTextLength() / 2;
      label
        .attr("text-anchor", "middle")
        .attr("x", Math.max(half, Math.min(x(compare.value), width - half)));
    }
    const listed = [...peers].sort(
      (a, b) =>
        (a.excluded ? 1 : 0) - (b.excluded ? 1 : 0) ||
        (a.value ?? Infinity) - (b.value ?? Infinity),
    );
    const basisNote =
      compare.basis === "peers"
        ? compare.peer_data === "reported"
          ? "Peers on figures from their annual reports, this company on its own. "
          : "Peers and this company on Yahoo's figures. "
        : !compare.trusted
          ? `The peers are not used yet: Yahoo's figure for this company is ${Math.abs(compare.yahoo_gap_pct)}% off its own report, so the peers wait for figures from their reports. The aggregated average stands in at half strength. `
          : "Too few peers with figures: the score uses the aggregated average at half strength. ";
    const average =
      compare.benchmark > 0 && averageOf
        ? ` The ${compare.benchmark_region} average for ${compare.benchmark_industry} is from ${averageOf}.`
        : "";
    el.append(
      W.el(
        "p",
        "wrl-caption",
        `${basisNote}Peers: ${listed.map((p) => `${p.name} ${p.excluded ? `(left out: ${p.excluded})` : p.value > 0 ? `${W.fmt(p.value)}x` : "(no figure)"}`).join("; ")}.${average}`,
      ),
    );
  });

  const LONG_TERM = ["strong_headwind", "headwind", "neutral", "tailwind", "strong_tailwind"];
  const HYPE = ["none", "building", "peak", "deflating", "washed_out"];
  company("co-industry", (el, co) => {
    el.replaceChildren();
    const industry = W.rows("industries").find((i) => listOf(i.companies).includes(co.slug));
    if (!industry) {
      el.append(
        W.el(
          "p",
          "wrl-caption",
          W.ok("industries") ? "No industry file places this company yet." : "—",
        ),
      );
      return;
    }
    const panel = (title, levels, level, summary, reviewed, kind) => {
      const box = W.el("article", "wrl-panel");
      box.append(W.el("h3", "wrl-label", title));
      const scale = W.el("div", "wrl-scale");
      for (const step of levels) {
        const pill = W.el("span", null, step.replace("_", " "));
        pill.setAttribute("aria-current", String(step === level));
        scale.append(pill);
      }
      box.append(scale);
      const text = W.el("p");
      W.text(text, summary ?? "Not assessed yet.");
      box.append(text);
      if (reviewed) box.append(W.el("p", "wrl-muted", `Reviewed ${W.fullDay(W.parse(reviewed))}`));
      const evidence = listOf(industry.evidence).filter((e) => e.kind === kind);
      if (evidence.length) {
        const list = W.el("ul", "wrl-evidence");
        for (const item of evidence) {
          const li = W.el("li", null, `${W.day(W.parse(item.date))}: ${item.claim} `);
          li.append(W.link("source", item.source_url));
          list.append(li);
        }
        box.append(list);
      }
      return box;
    };
    el.append(
      panel(
        `Long-term trend, 5-10 years: ${industry.name}`,
        LONG_TERM,
        industry.long_term_level,
        industry.long_term_summary,
        industry.long_term_reviewed,
        "long_term",
      ),
      panel(
        "Hype cycle: the market's mood",
        HYPE,
        industry.hype_level,
        industry.hype_summary,
        industry.hype_reviewed,
        "hype",
      ),
    );
  });

  // one figure by fiscal year
  const FIN = {
    revenue: { field: "revenue_m" },
    margin: { field: "op_margin_pct", pct: true },
    fcf: { field: "fcf_m" },
  };
  const money = (v) =>
    Math.abs(v) >= 1000 ? `${W.fmt(v / 1000, Math.abs(v) >= 10000 ? 0 : 1)}bn` : `${W.fmt(v, 0)}m`;
  for (const [key, f] of Object.entries(FIN)) {
    company(`co-fin-${key}`, (el, co) => {
      el.replaceChildren();
      const years = W.rows("financials").filter((r) => r.slug === co.slug && r[f.field] != null);
      if (!years.length) {
        el.append(W.el("p", "wrl-caption", W.ok("financials") ? "Not in the filed data." : "—"));
        return;
      }
      const show = (r) => (f.pct ? `${W.fmt(r[f.field])}%` : `${r.ccy} ${money(r[f.field])}`);
      if (years.length < 2) {
        el.append(
          W.el("p", "wrl-big", show(years[0])),
          W.el(
            "p",
            "wrl-caption",
            `Fiscal year ${years[0].fiscal_year}; earlier years are not in the data.`,
          ),
        );
        return;
      }
      const width = Math.max(200, el.clientWidth);
      const height = 150;
      const svg = d3
        .create("svg")
        .attr("width", "100%")
        .attr("viewBox", `0 0 ${width} ${height}`)
        .attr("role", "img")
        .attr(
          "aria-label",
          `${co.company} by fiscal year, ${years[0].fiscal_year} to ${years.at(-1).fiscal_year}; latest ${show(years.at(-1))}`,
        );
      el.append(svg.node());
      const x = d3
        .scaleBand()
        .domain(years.map((r) => r.fiscal_year))
        .range([4, width - 4])
        .padding(0.28);
      const y = d3
        .scaleLinear()
        .domain([
          Math.min(
            0,
            d3.min(years, (r) => r[f.field]),
          ),
          Math.max(
            0,
            d3.max(years, (r) => r[f.field]),
          ),
        ])
        .range([height - 24, 22]);
      const box = W.tip(el);
      svg
        .append("g")
        .selectAll("rect")
        .data(years)
        .join("rect")
        .attr("x", (r) => x(r.fiscal_year))
        .attr("width", x.bandwidth())
        .attr("rx", 3)
        .attr("y", (r) => Math.min(y(0), y(r[f.field])))
        .attr("height", (r) => Math.max(1, Math.abs(y(r[f.field]) - y(0))))
        .style("fill", dash.colors[0])
        .style("opacity", (r) => (r === years.at(-1) ? 1 : 0.55))
        .on("pointermove", (event, r) => {
          const [px, py] = d3.pointer(event, el);
          box.show([`Fiscal year ${r.fiscal_year}`, show(r)], px, py);
        })
        .on("pointerleave", box.hide);
      svg
        .append("line")
        .attr("x1", 0)
        .attr("x2", width)
        .attr("y1", y(0))
        .attr("y2", y(0))
        .style("stroke", "var(--cds-chart-axis)");
      const every = x.bandwidth() < 22 ? 2 : 1;
      svg
        .append("g")
        .selectAll("text")
        .data(years.filter((_, i) => (years.length - 1 - i) % every === 0))
        .join("text")
        .text((r) => `’${String(r.fiscal_year).slice(2)}`)
        .attr("x", (r) => x(r.fiscal_year) + x.bandwidth() / 2)
        .attr("y", height - 6)
        .attr("text-anchor", "middle");
      const lastYear = years.at(-1);
      svg
        .append("text")
        .attr("class", "wrl-strong")
        .text(show(lastYear))
        .attr("y", lastYear[f.field] >= 0 ? y(lastYear[f.field]) - 6 : y(0) - 6)
        .attr("text-anchor", "end")
        .attr("x", width - 4);
    });
  }

  const STATUS = {
    passed: ["Passed", "wrl-v-strengthened"],
    partly: ["Partly passed", "wrl-v-mixed"],
    failed: ["Failed", "wrl-v-weakened"],
    dropped: ["Dropped", "wrl-v-open"],
    open: ["Open", "wrl-v-open"],
  };
  company("co-checks", (ul, co) => {
    ul.replaceChildren();
    const checks = W.rows("checks").filter((c) => c.slug === co.slug);
    const rank = (c) => (c.status === "open" ? 1 : 0);
    checks.sort(
      (a, b) =>
        rank(a) - rank(b) ||
        d3.descending(a.judged ?? "", b.judged ?? "") ||
        d3.ascending(a.due ?? "9999", b.due ?? "9999"),
    );
    if (!checks.length) {
      ul.append(W.el("li", null, W.ok("checks") ? "No checks recorded." : "—"));
      return;
    }
    const seen = new Set();
    for (const c of checks) {
      const li = document.createElement("li");
      const [label, cls] = STATUS[c.status] ?? STATUS.open;
      const body = document.createElement("div");
      const question = W.el("p");
      W.text(question, c.question, seen);
      body.append(question);
      if (c.status === "open")
        body.append(
          W.el(
            "p",
            "wrl-result",
            c.due ? `Due ${W.fullDay(W.parse(c.due))}` : "No date announced yet",
          ),
        );
      else {
        const result = W.el("p", "wrl-result");
        W.text(
          result,
          `${c.result ?? ""}${c.judged ? ` (judged ${W.day(W.parse(c.judged))})` : ""}`,
          seen,
        );
        body.append(result);
      }
      li.append(W.el("span", `wrl-chip ${cls}`, label), body);
      ul.append(li);
    }
  });
  company("co-results", (ul, co) => {
    ul.replaceChildren();
    const found = W.rows("results_signals").filter((r) => r.slug === co.slug);
    if (!found.length) {
      ul.append(
        W.el(
          "li",
          null,
          W.ok("results_signals")
            ? "No revenue or margin change past the limits on the Briefing."
            : "—",
        ),
      );
      return;
    }
    const seen = new Set();
    for (const r of found) {
      const li = document.createElement("li");
      const text = document.createElement("div");
      const line = W.el("p");
      W.text(line, r.title, seen);
      text.append(line, W.el("p", "wrl-result", `${W.resultSource(r)}.`));
      li.append(W.el("span", null, W.fullDay(W.parse(r.date))), text);
      ul.append(li);
    }
  });

  company("co-dates", (ul, co) => {
    ul.replaceChildren();
    const events = W.upcoming(co.slug);
    if (!events.length) {
      ul.append(W.el("li", null, W.ok("calendar") ? "No dates announced yet." : "—"));
      return;
    }
    for (const e of events) {
      const li = document.createElement("li");
      const body = W.el("p");
      body.append(
        W.link(W.eventTitle(e), e.url),
        W.el("span", "wrl-muted", ` · ${W.eventStatus(e)}`),
      );
      const text = document.createElement("div");
      text.append(body);
      if (e.why) text.append(W.el("p", "wrl-result", e.why));
      if (e.watch) text.append(W.el("p", "wrl-result", `Looking for: ${e.watch}`));
      li.append(W.el("span", null, W.fullDay(W.parse(e.date))), text);
      ul.append(li);
    }
  });
  company("co-metrics", (tbody, co) => {
    tbody.replaceChildren();
    const rows = W.rows("metrics")
      .filter((m) => m.slug === co.slug)
      .reverse();
    for (const m of rows) {
      const tr = tbody.insertRow();
      tr.dataset.key = m.key;
      const cell = (text, cls) => {
        const td = tr.insertCell();
        td.className = cls;
        td.textContent = text;
        return td;
      };
      cell(m.period, "wrl-left");
      cell(m.metric, "wrl-left");
      cell(m.value, "");
      cell(m.unit, "wrl-left wrl-wrap");
      cell(m.note, "wrl-left wrl-wrap");
    }
  });
  company("co-history", (ul, co) => {
    ul.replaceChildren();
    const log = W.rows("research_log")
      .filter((r) => r.slug === co.slug)
      .reverse();
    const seen = new Set();
    for (const r of log) {
      const li = document.createElement("li");
      const when = W.el("div");
      const change = W.CHANGE[r.change] ?? W.CHANGE.unchanged;
      when.append(
        W.el("p", null, W.day(W.parse(r.date))),
        W.chip(W.MOVED.includes(r.change) ? r.change : "open", change.label),
      );
      const body = document.createElement("div");
      const effect = W.el("p");
      W.text(effect, r.effect, seen);
      const evidence = W.el("p", "wrl-result");
      W.text(evidence, r.evidence, seen);
      const source = W.el("p", "wrl-result");
      source.append("Source: ", W.link(r.source_title, r.source_url));
      body.append(effect, evidence);
      if (r.grounds) {
        const rests = W.el("p", "wrl-result");
        rests.append(W.term("Grounds"), `: ${r.grounds}`);
        body.append(rests);
      }
      body.append(source);
      li.append(when, body);
      ul.append(li);
    }
  });
})();
